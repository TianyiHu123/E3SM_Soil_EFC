# EFC-Lignin Integration into ELM — Campaign Implementation Plan

**Campaign:** Microbial-informed lignin decomposition in vertically resolved ELM soil biogeochemistry  
**Initial site / reference case:** NEON ABBY / `ABBY_ctrlvertsoc`  
**Computing platform:** NERSC Perlmutter CPU  
**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`  
**Document version:** 0.7 · 2026-11-30

> **Purpose and governance.** This document defines the campaign's scientific objectives, numerical contract, architectural decisions, reference assets, and enduring validation requirements. It is **not** a progress tracker, execution handoff, or authorization record. Detailed procedures, phase-specific acceptance checklists, job IDs, validation results, unresolved incidents, and implementation status belong in the corresponding `log/` reports and standalone Codex kickoff prompts. Revise this plan only when the scientific scope or a consequential campaign-level design decision changes.

## 1. Scientific objectives and experiment design

The primary objective is to assess how ELM's lignin litter decomposition and downstream soil carbon dynamics respond when the conventional **temperature × moisture** decomposition multiplier is replaced by a prescribed microbial extracellular enzyme functional class (**EFC**) lignin scalar.

The initial experiment is a controlled, **offline, one-way structural sensitivity test**:

- **Reference:** ABBY `I20TRCNPRDCTCBC`, with CNP nutrients, RD nutrient competition, CTC soil decomposition, and vertically resolved soil carbon (`use_vertsoilc=.true.`).
- **Control:** a scientifically equivalent historical simulation covering **2018-01-01 through 2024-12-31**, retaining full-component restart checkpoints at annual boundaries. The 2019-01-01 control state supplies the common initial condition for the treatment.
- **Treatment:** **2019-01-01 through 2024-12-31**, driven by fixed daily EFC-lignin predictions for ten active decomposition layers.
- **Intervention (accepted LITR3-only profile):** replace only the temperature–moisture multiplier of the lignin litter decomposition rate (`k_l3`, `i_litr3`); preserve all other pool kinetics, depth and oxygen factors, nutrient limitations, transfers, and bookkeeping.
- **Additional sensitivity (LITR3+SOIL3 profile):** the same prescribed EFC scalar also replaces the temperature–moisture multiplier of the soil-3 decomposition rate (`k_s3`, `i_soil3`), using that pool's independent native base rate. This is a separate named experiment with its own SourceMods and executable (§2.1, §4.10). The ensemble implementation choice remains pending review of that experiment.
- **Controlled factors:** retain the reference parameter, forcing, surface, domain, CO₂, and relevant initialization configurations unless a difference is explicitly part of a documented experiment.
- **Scope boundary:** the initial ABBY experiment remains a single-site, single-case, offline one-way sensitivity test. No EFC retraining, online Python–Fortran exchange, additional-site generalization, or surrogate–MCMC calibration is part of that initial experiment. The campaign **extension** described in §4.8 and §6 applies a reviewed CN/CTC EFC profile to the existing NEON PPE2 ensemble, ending when the campaign produces **compatible ELM outputs**. Surrogate and MCMC development remain outside this campaign.

**Interpretation limits.** The prescribed EFC series is inferred from existing control hydrothermal states and does not respond to feedbacks in the EFC-driven run. Option A applies a **per-layer min–max normalization over a defined reference period**; it is not a physically calibrated kinetic parameterization, removes absolute between-layer abundance information, can set a layer's minimum multiplier to zero, and has a range different from the original `t_scalar * w_scalar` multiplier. For the accepted ABBY default product that period is the full 2019–2024 control period. For the PPE2 ensemble, shared min–max bounds are calculated across the declared member population and reference dates independently for each site and layer, then frozen; per-member min–max remains an explicit reproducibility option and is not the production default. Results must be interpreted as retrospective structural sensitivity, not as a prospective or independently calibrated enzyme-kinetics prediction.

**Reusable contract vs. concrete ABBY experiment.** This plan defines two things that must be kept distinct:

- a **reusable EFC implementation contract** for single-site historical CN/CTC runs on the currently validated soil-layer configuration (the reader, exporter, validator, generic configuration template, and their data/clock/normalization rules), and
- the **concrete ABBY experiment** and its accepted reference assets (ABBY's specific 2019–2024 dates, ten active layers, control-case names, forcing product, and restart provenance).

ABBY's dates, ten active layers, and control-case names remain valid **reference information for the ABBY experiment**. They are **not** universal requirements for every EFC forcing file or future site. Where the contract states a general rule, a site (ABBY, JERC, or another) satisfies it through data and configuration, deriving dates and dimensions from the source product rather than from hardcoded constants. The reusable path targets **one site / one grid cell** per run; regional/global forcing and spatial mapping are out of scope (§4.7, deferred work).

## 2. Scientific and numerical contract

### 2.1 Decomposition-rate intervention

Two named **profiles** share the same reader, forcing file, clock/date matching, and default-OFF namelist. They differ only in which pool rates replace `t_scalar*w_scalar` with the prescribed EFC scalar. Each profile has a distinct campaign SourceMods tree and must be compiled to a distinct executable. The control (EFC OFF) arithmetic of a profile is identical to native CN/CTC for every pool that profile can modify.

**LITR3-only (accepted).** The original experiment replaces only the lignin litter rate:

```fortran
! Reference (schematic; actual source controls rate conversion)
decomp_k(c,j,i_litr3) = k_l3 * t_scalar(c,j) * w_scalar(c,j) &
                         * depth_scalar(c,j) * o_scalar(c,j) / dt

! EFC treatment when explicitly enabled (LITR3-only profile)
decomp_k(c,j,i_litr3) = k_l3 * efc_lignin_scalar(c,j) &
                         * depth_scalar(c,j) * o_scalar(c,j) / dt
```

**LITR3+SOIL3 (additional sensitivity).** The same scalar and the same depth, oxygen, and timestep conversion are applied to both `i_litr3` and `i_soil3`, each with its **independent native base rate** (`k_l3` and `k_s3`). Transfer fractions and C/N/P accounting are unchanged. `is_lignin(i_soil3)` remains `.false.`; EFC is not multiplied by native `t_scalar*w_scalar`.

```fortran
! EFC treatment when explicitly enabled (LITR3+SOIL3 profile)
decomp_k(c,j,i_litr3) = k_l3 * efc_lignin_scalar(c,j) &
                         * depth_scalar(c,j) * o_scalar(c,j) / dt
decomp_k(c,j,i_soil3) = k_s3 * efc_lignin_scalar(c,j) &
                         * depth_scalar(c,j) * o_scalar(c,j) / dt
```

**Whole-SOIL3 interpretation.** SOIL3 receives carbon from both LITR3 and SOIL2 and transfers to SOIL4. The dual-pool intervention regulates turnover of the **entire** SOIL3 pool. It does not distinguish lignin-derived carbon from other carbon within SOIL3. Scientific contrasts for this experiment are (1) dual-pool ON minus matched dual-pool OFF and (2) dual-pool ON minus the accepted LITR3-only ON.

The actual Fortran implementation must follow ELM's existing timestep, index, initialization, and transition conventions; these schematics are not drop-in code patches. The control formula remains the **default (EFC OFF)** for both profiles, including any other `t_scalar` and `w_scalar` diagnostic calculations. Do not alter pools outside a profile's named targets, the non-vertical branch, or C/N/P and mass-conservation pathways. Which profile is used for the PPE2 ensemble remains a review decision after the dual-pool experiment.

### 2.2 Soil-layer mapping

**General contract.** The EFC forcing covers exactly the model's **active decomposition layers**: the file layer count must equal the initialized model `nlevdecomp`, and the layer coordinate must be the ordered `1 … N` convention, with source axis identity and ordering verified before use. There is no deep-layer extrapolation or layer fallback formula; active-layer count and depth metadata are **derived from the input/source data**, not fixed to a particular number in generic code. The current soil-layer configuration is the validated scientific configuration; physical-depth comparison against ELM, vertical interpolation/remapping, and validation of alternative grids are deferred (§4.7).

**Concrete ABBY instance.** For the specified ABBY configuration, ELM has `nlevsoi=10`, `nlevgrnd=15`, `nlevdecomp=10`, and `nlevdecomp_full=15`. The active decomposition-rate and flux loops operate over `j=1:nlevdecomp`. Some related history arrays are allocated with a 15-layer dimension, but **layers 11–15 are not active decomposition layers**. The ABBY EFC forcing therefore covers exactly ten layers (`1..10`), without deep-layer extrapolation or a layer-11–15 fallback formula.

### 2.3 EFC forcing specification

**Reference input:** an EFC comparison NetCDF variable of per-layer normalized lignin relative abundance produced by `efc-model-refactor` for the site (for ABBY, `lignin_mean_minmax(time, soil_layer)`).
**ELM-compatible product (ABBY instance):** `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc` (path relative to campaign root).

#### General forcing contract (reusable)

| Property | Required contract |
|---|---|
| Scalar variable | `efc_lignin_scalar(time, levdcmp)`, dimensionless, `float64` |
| Time coverage | **Arbitrary supported coverage**, including partial years; any contiguous daily span is acceptable. No particular years, no required number of complete years, no fixed record count, no required January-1 origin, and no required zero first numeric offset. |
| Calendar | CF `noleap` (365-day), no February 29 |
| Time coordinate | Daily records on a supported "`days since` …" origin. The **actual time coordinate must be validated**: valid calendar dates, strictly increasing, unique, and contiguous (one record per day, no gaps/duplicates/reordering). Record count and dimensions are **derived from the file**, not fixed. |
| Soil dimension | `levdcmp=N` equal to the initialized model `nlevdecomp`, ordered layer identifiers `1 … N` (§2.2) |
| Depth metadata | `soil_node_depth_cm(levdcmp)` (or equivalent) in its established units, source-consistent ordering, carried through from source |
| Values | Exactly preserve the Option A normalized values (no interpolation, clipping, or renormalization); finite and within `[0,1]` |
| Temporal application | Daily step function, held constant at all subdaily timesteps on the corresponding ELM date |

**Coverage vs. execution segment (containment, not equality).** At initialization the reader compares the forcing coverage with the dates required by the **current model execution segment**, obtained from the initialized ELM clock (§2.4). The requirement is **coverage containment**: every model date in the segment must be present in the forcing. The file may contain **additional records before or after** the requested segment. File length and run length need not be equal. For **continuation** runs, coverage need not extend back to the original simulation start — only the current segment must be covered. The implementation must **not** introduce duplicate manual model-start/model-end namelist settings to express the segment; the initialized clock is authoritative.

**Normalization reference period vs. file coverage vs. execution period.** These three windows are distinct and must not be conflated:
- the **normalization reference period** is the window over which Option A per-layer min–max normalization was computed (provenance of the scalar values; for the accepted ABBY default product, the 2019–2024 control period; for the PPE2 ensemble, the declared shared-reference dates of the member population, §4.8);
- the **forcing-file coverage** is the set of dates actually present in the product;
- the **model execution period** is the segment the current run integrates.
Normalization provenance is preserved from the source product; it is **not** inferred from an arbitrary export window. Option A normalization, the upstream normalization algorithm, and the supplied scalar values are preserved as-is: no subsetting workflow, no renormalization, and no new normalization option in the campaign exporter. The **upstream** session produces the normalized products (including the frozen shared-reference bounds for the ensemble); the campaign exporter **copies those values exactly**. The validator reports observed per-layer extrema; it does **not** require that every exported layer span the full `[0,1]` range or that values vary over the exported records. Known full-period ABBY extrema may remain **fixture-specific** regression assertions, not general requirements. The frozen default ABBY EFC input (`efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`) remains the single-case ON forcing and is **not** replaced by ensemble products.

**Shared contract.** The exporter, validator, and standalone tests apply the **same** general date and dimension contract (dates/dimensions derived from source data), so a site is supported through data and configuration rather than code specialization.

The ELM interface must check coverage containment, layer ordering, value validity, and date-to-record mapping before use; invalid input fails explicitly rather than silently substituting or interpolating. A resumed model determines its forcing day from **the current simulation calendar** (§2.4), not an assumed timestep offset. The implementation loads the small forcing dataset at an appropriate initialization point and avoids I/O in the decomposition hot loop. MPI/thread/device safety and the mapping from site-level values to the ELM column require explicit treatment.

#### Concrete ABBY instance

| Property | ABBY value |
|---|---|
| Time coverage | 2019-01-01 through 2024-12-31 (2,190 no-leap days) |
| Time coordinate | `days since 2019-01-01 00:00:00`, contiguous day offsets `0..2189` |
| Soil dimension | `levdcmp=10`, identifiers `1..10`; `soil_node_depth_cm(levdcmp)` |
| Normalization reference period | 2019–2024 (full ABBY control period) |

These ABBY values are the validated instance of the general contract above; they are reference facts for the ABBY experiment, not universal requirements.

### 2.4 DATM meteorological-forcing alignment

The atmospheric (DATM) meteorological forcing year and the model initialization date are **distinct controls** and must be configured consistently. `RUN_STARTDATE` (and, for a full branch restart, `RUN_REFDATE`) sets the model's calendar start; the DATM stream `yearAlign`/`yearFirst`/`yearLast` sets which meteorological data year is served for each model year via the stream cycling map `dataYear = yearFirst + modulo(modelYear − yearAlign, nYears)`.

For a **calendar-matched historical transient**, the contract is **model year Y → meteorological data year Y**. With a stream whose first data year is `yearFirst`, this requires `yearAlign = yearFirst`, independent of the transient's start year. The validated ABBY configuration is:

```text
yearAlign = 2018
yearFirst = 2018
yearLast  = 2024
```

which serves 2019→2019 … 2024→2024 for the 2019–2024 transient. Deriving `yearAlign` from the transient start year is incorrect whenever the run starts later than `yearFirst` (it shifts the forcing one or more years early). The case-generation workflow must compute `yearAlign` from the meteorological first year for calendar-matched transients and **validate the expected model-year→data-year mapping before simulation**, failing explicitly if calendar-matched forcing cannot be achieved with the available data. The deliberate multi-year forcing **cycling** used by AD/final spinup is a separate, intended mode and must be preserved.

### 2.5 Model-clock interpretation for forcing selection

Startup, continuation, and timestep-boundary handling for selecting the daily forcing record must be **consistent** between the initialization coverage check (§2.3) and runtime record selection. Both use the same interpretation of the initialized ELM clock:

- **Startup** runs select the record for the clock's start date on the first step (the initial startup call must map to the first required segment date, not an off-by-one date).
- **Continuation** runs select the record for the resumed segment's current date, determined from the model calendar and independent of elapsed timestep count (restart-safe).
- **Timestep-boundary** handling uses a single, documented convention for mapping a model timestep to its applicable calendar day, applied identically at every step.

The reader derives the execution segment's required dates from this clock at initialization and checks coverage containment against the forcing; at run time it maps each step's model date to a record with an exact date match. Standalone tests must exercise the **production** clock-to-date logic — including the initial startup call and a continuation step — rather than a reimplemented copy of that logic. The existing CN initialization location is retained; a common initialization restructuring is **not** part of this contract.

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

- **EFC model development:** `/pscratch/sd/t/tianyihu/efc-model-refactor` (parallel Track A; lignin-only production capability, two-pass raw prediction, frozen shared-reference normalization, exporter-ready member products).
- **EFC operational products:** `/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ctrlvertsoc/operational/attempt3/`.
- **Option A source data:** `scalar_comparison/ABBY_ctrlvertsoc_lignin_vs_scalars.nc` beneath that operational directory.
- **PPE2 source ensemble:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/`. Original member identifiers and existing output conventions are preserved. Parameter design, scrambled Sobol matrix, and per-site case settings live under that root; they are not recreated here.

### Reusable site preparation (exporter, validator, configuration template)

The exporter, validator, and a generic configuration template must support ABBY, JERC, and other single sites through **data and configuration changes**, not code edits per site. A modest extension of the existing interfaces is sufficient; a new configuration framework is unnecessary.

- Dates, record count, and active-layer count/metadata are **derived from the source data**, not hardcoded. The exporter verifies source axis identity and layer ordering before writing canonical `1 … N` layer indices, and preserves the supplied depth coordinate and its established units.
- Site identity, **source control-case** identity, and normalization provenance come from verified source metadata or explicit preparation inputs — not from constants baked into generic code or templates. Hardcoded ABBY identity and personal absolute paths are removed from reusable code/templates.
- Source-product provenance (the upstream normalized-lignin product and its normalization reference period) is preserved end to end.
- The **source control case** (the simulation that produced the hydrothermal states used to derive the forcing) is distinct from the **target EFC treatment case** (the EFC-ON run); their names need not match.
- An explicitly named ABBY example and the ABBY historical reproduction records are retained as reference instances of the reusable path.

### Campaign-owned reference assets

- **Historical annual-control case:** `case/ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC`.
- **Annual-control run:** `ABBY/control/ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC/run`.
- **Accepted EFC-OFF operational control (`efc_control`):** `case/ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC` (run `ABBY/efc_control/ABBY_efc_control_I20TRCNPRDCTCBC/run`). The designated EFC-OFF scientific reference (see §4.4).
- **Validated EFC forcing:** `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`.
- **Baseline SourceMods:** `SourceMods/control-baseline/src.elm/` (frozen).
- **LITR3-only EFC SourceMods (accepted):** `SourceMods/control-efc/src.elm/` (frozen for this additional experiment; do not modify in place).
- **LITR3+SOIL3 EFC SourceMods (additional sensitivity):** `SourceMods/control-efc-l3s3/src.elm/` (separate tree and executable; §4.10).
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

The OLMT `feature/pmcpu-efc` workflow provides the backward-compatible capabilities this depends on: **prepare-without-submission** (`--prepare-only`), **external startup `finidat` initialization** for the transient stage (independent of spinup execution), the **corrected DATM forcing-year alignment** of §2.4, and the **single-case EFC configuration and compact logging** of §4.9. Preparation must fail safely on unexpected existing paths or build errors. A shared 2019 checkpoint does not represent parameter-specific equilibrated spinup states; PPE2 members use **member-specific** control-history restarts and EFC products (§4.8). Surrogate–MCMC integration remains outside this campaign.

### 4.3 EFC reader, build integration, and case isolation

The EFC module has an explicit default-OFF enable control and a forcing-file path implemented as a **standalone** namelist (`efc_lignin.nml`, Fortran group `efc_lignin_inparm`) staged in the run directory. OLMT generates that sidecar from an explicit configuration section (§4.9); the settings are **not** forwarded as arbitrary native `user_nl_elm` entries. The implementation must preserve the existing three SourceMods files and correctly register any additional Fortran module in the E3SM build system. Named EFC profiles occupy separate SourceMods trees and independently compiled executables (§4.10); neither the original executable, the frozen control build, nor the accepted LITR3-only binary should be overwritten by another profile. Normal configurations without EFC settings remain OFF.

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
- **`elm-olmt`** (worktree `elm-olmt-efc`, branch `feature/pmcpu-efc`) — model case generation, external startup initialization, DATM forcing alignment, single-case EFC sidecar generation, compact launch logging, and ensemble infrastructure. Ensemble **external** initialization remains unsupported until the joined ensemble phase (§4.8); normal OLMT parameter/member creation stays authoritative.
- **`NEON_ctrlvertc_efc`** (this campaign repository) — campaign-specific SourceMods, forcing products, configuration snapshots, scripts, scientific documentation, and validation results.

EFC scientific changes are implemented **through campaign-owned SourceMods** (`SourceMods/control-efc/src.elm/`), keeping `E3SM_Hu` unchanged. Any unavoidable native-build dependency on `E3SM_Hu` must be documented and approved rather than silently introduced.

### 4.6 Infrastructure issues outside this scientific integration

The Perlmutter/CIME machine environment may produce module-unload warnings from the `pm-cpu` machine configuration. **General cleanup of `config_machines.xml`, module unload/load policies, or an OLMT environment-mode redesign is an independent infrastructure task**, not a feature of the OLMT prepare-only/external-restart extensions. Use a demonstrably working environment for validation and separately investigate genuine compiler or dynamic-library failures; do not conflate benign warnings with failed runtime initialization.

### 4.7 Model scope and deferred work

The current scope targets the existing **CN/CTC** lignin implementation on **one site / one grid cell** with the validated soil-layer configuration. The following are preserved as-is:

- existing depth, oxygen, timestep conversion, diagnostics, and C/N/P accounting;
- default-OFF behavior;
- existing accelerated-spinup code and configuration behavior — **no EFC-plus-spinup rejection is added**. EFC spinup with climatological inputs will be addressed in a later phase.

Named profiles (§2.1, §4.10) select which pools replace `t_scalar*w_scalar`. The accepted LITR3-only implementation remains available. The additional LITR3+SOIL3 sensitivity is a separate SourceMods/executable identity and is **not** a silent in-place change to the accepted profile.

The PPE2 ensemble application of a **reviewed** CN/CTC EFC profile is **in scope as a campaign extension** (§4.8, §6). Profile choice for that ensemble remains pending review of the dual-pool experiment. The frozen default ABBY forcing and the accepted LITR3-only single-case OFF/ON references are unchanged.

Explicitly deferred (out of scope for this contract):

- CENTURY, BeTR, and FATES compatibility work or new decomposition-mode guards;
- regional/global forcing and spatial mapping;
- alternative calendars, online Python–Fortran coupling, and GPU validation;
- surrogate and MCMC development;
- missing-value metadata handling, imputation, or related features (existing finite-value and `[0,1]` checks remain);
- physical-depth comparison against ELM, vertical interpolation/remapping, and alternative-grid validation (§2.2).

This plan does **not** claim support for alternative grids or decomposition models; such support would require a separate, approved scope extension.

### 4.8 PPE2 ensemble EFC architecture

The ensemble extension applies a **reviewed** CN/CTC EFC profile (§2.1) to the existing NEON PPE2 vertically resolved ensemble. It does not reopen the Fortran reader contract (§2), the production initialization method (§4.2), or the frozen default ABBY Option A file. The choice between LITR3-only and LITR3+SOIL3 for production members is a review decision after Phase 06B2; it is not made here.

**Scientific mapping.** Each PPE2 member uses EFC predicted from **its own control history**. Shared min–max bounds are calculated across the declared member population and reference dates independently for each site and layer, then **frozen**. Per-member min–max remains an explicit reproducibility option; it is not the production default. File coverage, the normalization reference period, and the model execution period remain separate (§2.3). The upstream Track A session generates the normalized member products and the frozen shared-reference metadata; the campaign exporter copies values exactly and does not renormalize.

**Case identity and overrides.** Normal OLMT parameter/member creation remains authoritative. Later EFC overrides add only `member_id`, `finidat`, and `efc_lignin_file`. The shared parameter-design identity is recorded once. Original PPE2 member identifiers and existing output conventions are preserved. Configurations without an EFC section remain OFF.

**Join condition.** Single-case OLMT EFC OFF/ON support and compact logging (§4.9) join with Track A's exporter-ready normalized member products and one frozen normalization reference. The joined phase then: passes exporter shared-reference metadata through and exports production member forcings; joins products and restart inventory by original `member_id`; uses the minimal `member_id` / `finidat` / `efc_lignin_file` mapping; extends OLMT ensemble external initialization while retaining normal parameter-file creation; and stages a small paired OFF/ON ensemble pilot before full production. Full ensemble production and output-format validation follow that pilot. The campaign ends with compatible ELM outputs.

**PPE2 source.** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/`. Completed spinup C/N preprocessing is not redone. If a member 2019 ELM restart is not present as a native `finidat`, a native-bridge replay belongs to ensemble preparation; it does not affect the default-case single-site test.

### 4.9 OLMT single-case EFC configuration and compact logging

OLMT is the production generator of isolated single-site historical cases. Cloning an accepted case and writing `efc_lignin.nml` by hand is not a substitute for this interface.

**Configuration.** An explicit `[efc]` section supplies `use_efc_lignin` (boolean) and `efc_lignin_file` (path). These are OLMT inputs that generate the standalone runtime file; they are not native `user_nl_elm` entries. Resolved settings live on the case object. After the actual run directory exists, OLMT stages `<RUNDIR>/efc_lignin.nml` with Fortran group `efc_lignin_inparm`. A durable copy in the case directory is restaged after later `preview_namelists` calls, including those in generated launch scripts.

Required behaviour:

- No `[efc]` section: default OFF; no forcing file is required.
- Explicit OFF: no EFC NetCDF is required or opened; a stale ON sidecar from an earlier preparation must not remain.
- Explicit ON: enable setting true and a resolved existing forcing path.
- Existing initialization without the new options stays intact.
- Configuration is reusable across sites; site paths and dates belong in the experiment config, not in OLMT code.
- `srcmods` is the directory that **contains** `src.elm` (LITR3-only: `SourceMods/control-efc/`; LITR3+SOIL3: `SourceMods/control-efc-l3s3/`), because OLMT copies that directory's contents into CIME `SourceMods`.

### 4.10 Named EFC SourceMods profiles and executables

Campaign SourceMods are the sole scientific-code path. Two profiles must not share a writable build or run directory:

| Profile | SourceMods | Role |
|---|---|---|
| LITR3-only (accepted) | `SourceMods/control-efc/` | Original lignin-litter intervention; frozen for the dual-pool experiment |
| LITR3+SOIL3 (sensitivity) | `SourceMods/control-efc-l3s3/` | Additional experiment: same scalar on `i_litr3` and `i_soil3` |

The dual-pool tree is a complete copy of the accepted profile with the rate-assignment change confined to the vertical `use_vertsoilc` loop in `DecompCascadeCNMod.F90`. Each target is assigned exactly once along the selected ON/OFF path. The reader, namelist, forcing file, and OLMT `[efc]` interface are reused; no new runtime pool-selection namelist is added. A nonempty OLMT `exeroot` **reuses** an existing binary and does not compile, so a new profile must be built with an empty `exeroot` into an isolated `<runroot>/<casename>/bld`.

Required scientific contrasts for the dual-pool experiment: dual-pool ON − matched dual-pool OFF, and dual-pool ON − accepted LITR3-only ON. EFC-OFF of the new executable must first reproduce the accepted LITR3-only OFF run.

Member manifests and removal of the ensemble external-initialization guard belong to the joined ensemble phase (§4.8), not to this single-case interface.

**Compact logging.** Single-case generated launchers apply the same targeted policy already used for ensemble members: discard executable stdout, filter only the established PIO warning flood (`PIO: WARNING`) from stderr, and write the remainder to `e3sm_error.txt`. Component logs, scientific outputs, and actual model/`srun` failure status are retained. The single-case PID wait and skip-postprocessing-on-failure behaviour are preserved. This is a consistency change, not an ensemble scheduler redesign.

## 5. Scientific evaluation and durable quality requirements

The campaign's validation strategy is to establish a reference baseline before introducing EFC, then isolate the EFC intervention from all other changes:

- **Source/input equivalence:** record source revisions, compiler/toolchain, executable hashes, original/baseline SourceMods hashes, key case XML/namelists, forcing, parameter, surface/domain files, and restart provenance.
- **Temporal integrity:** compare decoded `noleap` timestamps and complete record coverage; examine first/last model steps, year changes, and the 2020/2024 February transitions without a leap day.
- **Restart integrity:** verify complete component restart sets and pointer files, demonstrate independent full-state continuation, and compare end-of-year scientific restart states rather than requiring binary NetCDF-file identity.
- **Control regression (EFC-OFF equivalence):** with EFC OFF, the EFC-capable build must reproduce the accepted `efc_control` from the same 2019 restart, forcing, corrected DATM alignment, and startup initialization; prefer elementwise (bitwise) equality where the binary and configuration permit it, otherwise quantify and justify deviations. This precedes any EFC-ON interpretation (§4.4).
- **Intervention specificity:** EFC ON must change only the pools named by the active profile (`i_litr3` for LITR3-only; `i_litr3` and `i_soil3` for LITR3+SOIL3). Verify the applied layer/day scalar and the corresponding `K_*` fields, with native formulas for unmodified diagnosed pools. Downstream hydrothermal or native-pool-rate differences can arise through feedback and are not themselves proof of an unintended code change.
- **Biogeochemical integrity:** check carbon/nitrogen consistency, transfer accounting, decomposition fluxes, missing values, and unexpected pool changes; preserve oxygen and depth effects.
- **Response interpretation:** evaluate `LITR3C`, `LITR3_HR`, `HR`/soil respiration, `TOTSOMC`, `TOTSOMN`, `TSOI`, `H2OSOI`, and, for the dual-pool experiment, `SOIL3C`, `SOIL3_HR`, `K_SOIL3`, and the recorded SOIL3 cascade transfers where available. Distinguish direct rate changes from accumulated pool feedback and the limitations of offline, retrospectively normalized forcing. Label potential coefficients separately from realized respiration/transfer fluxes. Do not treat `LITR3_HR` and `SOIL3_HR` as additive with `HR` (they are components of it).
- **Reproducible execution:** keep scripts, config snapshots, job and validation evidence in `scripts/` and `log/`; run simulations through the scheduler; do not modify accepted controls or delete intermediate restart files.

## 6. High-level workstreams

The campaign is organized into the following logical workstreams, which define **dependencies and scope, not completion status**. Earlier ABBY single-case workstreams remain the scientific foundation. The campaign extension proceeds as parallel tracks that join before ensemble production:

| Workstream | Enduring output or purpose |
|---|---|
| Source and input audit | Pin scientific source, baseline configuration, restart conventions, and EFC data provenance |
| EFC forcing preparation | Produce a validated no-leap Option A NetCDF whose layer count and daily coverage are derived from the source product (ABBY instance: ten layers, 2,190 days) |
| Annual-control reproduction | Preserve a scientifically equivalent 2018–2024 control and annual full-component restart sets |
| Restart and OLMT workflow validation | Retain full 2019 branch restart as the exact-continuation reference; provide OLMT prepare-only/external startup-`finidat` initialization with corrected DATM alignment; validate a fresh OLMT baseline build |
| EFC-OFF operational control | Produce and preserve the accepted startup-initialized `efc_control` (2019–2024) as the EFC-OFF reference |
| EFC Fortran integration | Implement the opt-in reader and named-profile decomposition substitutions in campaign SourceMods |
| Regression and pilot tests | Establish EFC-OFF equivalence to `efc_control`, then diagnose short EFC-ON runs |
| Historical sensitivity analysis | Quantify 2019–2024 EFC effects relative to the paired control |
| Parallel Track A (efc-model-refactor) | Ensemble handling, lignin-only production capability, two-pass raw prediction followed by frozen shared-reference normalization, independent diagnostics, and exporter-ready member products |
| Phase 06A | Campaign-plan update (this document) and a focused PPE2 inventory |
| Phase 06B | OLMT single-case EFC OFF/ON support, compact logging, and default-case reproduction of the accepted ABBY LITR3-only OFF/ON pair |
| Phase 06B2 | Additional LITR3+SOIL3 EFC sensitivity: isolated SourceMods/executable, matched OFF/ON historical pair, dual-pool formula checks, and contrasts versus OFF and versus LITR3-only. Ensemble profile choice remains pending review of these results. |
| Joined Phase 06C | Exporter shared-reference metadata passthrough and member exports; minimal restart/EFC manifest; OLMT member-specific external initialization; small paired ensemble pilot |
| Phase 06D | Full EFC ensemble production and output-format validation (compatibility with existing preprocessing) |

The campaign ends with compatible ELM outputs. Surrogate and MCMC development are outside this campaign extension.

Implementation status, approval gates, file-level coding instructions, and next actions are intentionally omitted from this document; consult the phase-specific kickoff and `log/` materials instead.

## 7. Plan revision history

This history records **campaign-design changes only**, not execution milestones.

| Version | Date | Design change |
|---|---|---|
| 0.1 | 2026-11-24 | Initial ABBY EFC-lignin offline sensitivity design and experiment boundaries |
| 0.2 | 2026-11-25 | Added independent 2019 branch validation and reusable OLMT prepare-only/external-initialization requirements; separated general CIME environment maintenance |
| 0.3 | 2026-11-25 | Refactored the plan into a stable scientific/architecture reference; removed phase status and operational handoff content without changing experiment scope |
| 0.4 | 2026-11-26 | Adopted the validated campaign architecture: retained the full CIME branch restart as the exact-continuation validation method (§4.1) while making startup-from-`finidat` via OLMT `--prepare-only` the production initialization (§4.2); added the DATM forcing-year alignment contract `yearAlign=yearFirst` for calendar-matched transients with pre-run mapping validation (§2.4); designated the Phase-03B-F4 `ABBY_efc_control_I20TRCNPRDCTCBC` as the operational EFC-OFF reference and required staged EFC-OFF equivalence before EFC-ON attribution (§4.4); documented `E3SM_Hu`/`elm-olmt`/campaign repository separation with EFC via campaign SourceMods (§4.5). Scientific contracts (lignin-only intervention, Option A forcing, ten active layers, daily no-leap forcing, C/N/P accounting, diagnostics) unchanged. |
| 0.5 | 2026-11-27 | Separated the **reusable single-site EFC implementation contract** from the **concrete ABBY experiment** (§1). Generalized the forcing specification (§2.3) to accept arbitrary supported no-leap daily coverage (including partial years) with dates/records/dimensions derived from the file; removed fixed-year, six-complete-year, 2,190-record, January-1-origin, and zero-first-offset requirements; replaced run-length equality with **coverage containment** against the current model execution segment from the initialized clock, permitting extra records and continuation segments without coverage back to the original start, and without duplicate manual start/end namelist settings. Added the model-clock interpretation contract for startup/continuation/timestep-boundary record selection with tests exercising production clock-to-date logic (§2.5). Reframed soil-layer mapping as file-count = `nlevdecomp` with dims derived from input, ABBY ten layers as the concrete instance (§2.2). Distinguished normalization reference period, file coverage, and execution period; kept Option A and supplied values; dropped downstream "every layer spans [0,1] / must vary" requirements, keeping ABBY extrema as fixture-specific assertions (§2.3). Added reusable site-preparation contract for ABBY/JERC/other via data/config, source vs target case distinction, de-hardcoded identity/paths (§3). Added model scope and deferred work: CN/CTC single-site only, preserve default-OFF and existing spinup behavior with **no EFC-plus-spinup rejection**, defer CENTURY/BeTR/FATES, regional/global, alternative calendars/online/GPU/ensemble, and missing-value handling (§4.7). Documentation-only; lignin-only intervention and accepted architecture (§4.1–4.6) unchanged. |
| 0.6 | 2026-11-29 | Extended the campaign to a PPE2 ensemble application of the **same** lignin-only intervention, ending at compatible ELM outputs; surrogate/MCMC remain out of scope (§1, §4.7, §6). Documented ensemble scientific mapping: member-specific EFC from own-control history; frozen shared min–max per site/layer with per-member min–max as a reproducibility option; upstream normalization with exact exporter copy; distinct file-coverage / normalization / execution windows; OLMT member creation remains authoritative with later overrides limited to `member_id` / `finidat` / `efc_lignin_file`; original PPE2 IDs preserved; configs without EFC stay OFF (§2.3, §4.8). Added OLMT single-case EFC sidecar contract and compact `e3sm_error.txt` logging (§4.3, §4.9). Replaced the previous “ensemble expansion is deferred” clause with the Track A / 06A–06D sequence and 06C join condition (§6). Frozen default ABBY forcing and accepted single-case architecture (§4.1–4.6) unchanged. |
| 0.7 | 2026-11-30 | Named two EFC profiles (§2.1, §4.10): accepted **LITR3-only** and additional **LITR3+SOIL3** sensitivity using the same scalar and independent native base rates, with whole-SOIL3 interpretation (turnover of the entire SOIL3 pool; no lignin-derived vs other-C split). Required separate SourceMods/executables; inserted Phase 06B2 between 06B and 06C without renumbering 06C/06D (§6). Ensemble profile choice is pending review of 06B2. Frozen default ABBY forcing, reader contract, and accepted LITR3-only assets unchanged. |
