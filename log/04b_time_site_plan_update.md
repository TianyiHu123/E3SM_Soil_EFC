# Phase 04B — Plan Update: Time Coverage & Single-Site Reuse Contract

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Starting revision:** plan `Implementation_Plan.md` **v0.4**; branch HEAD `3e7f8fd14129109ca744e9422390f23e63c4263e` (audited Phase 04B correction)
**Date:** 2026-11-27
**Nature:** **documentation only** — no Fortran, Python, shell, config, forcing, or test changes; no case build or job.

## Documents changed

- `Implementation_Plan.md` → **v0.5** (85 insertions, 13 deletions).
- `log/04b_time_site_plan_update.md` (this report).

`README.md` was reviewed and left unchanged: its date/record/layer mentions describe the **concrete ABBY accepted assets** (the `efc_control` 2019–2024 transient and the ABBY forcing `time=2190, levdcmp=10`), which remain correct ABBY reference facts and do not contradict the generalized contract. Historical phase reports were not rewritten; superseded requirements are explained here and in the v0.5 revision-history entry.

## Main contract changes

1. **Reusable contract vs. concrete ABBY experiment (§1).** Added explicit framing: the plan defines a reusable single-site EFC implementation contract (reader/exporter/validator/template + data/clock/normalization rules) separately from the ABBY experiment and its accepted assets. ABBY's dates, ten layers, and control-case names are reference facts for the ABBY instance, not universal requirements.

2. **General forcing specification (§2.3).** Rewritten into a general contract + an ABBY instance table:
   - accepts arbitrary supported no-leap daily coverage, including partial years; dates, record count, and dimensions are derived from the file;
   - removed fixed-year, six-complete-year, 2,190-record, January-1-origin, and zero-first-numeric-offset requirements;
   - requires validation of the actual time coordinate (valid dates, strictly increasing, unique, contiguous);
   - replaced file/run length equality with **coverage containment** against the current model execution segment obtained from the initialized ELM clock; extra records before/after are allowed; continuation segments need not cover back to the original start; no duplicate manual model-start/end namelist settings;
   - distinguished **normalization reference period**, **file coverage**, and **model execution period**; preserved Option A and supplied values; removed "every exported layer must span `[0,1]` / must vary" downstream requirements; validator reports per-layer extrema; ABBY full-period extrema may remain fixture-specific regression assertions;
   - exporter, validator, and tests share the same general date/dimension contract.

3. **Model-clock interpretation (§2.5, new).** Consistent startup / continuation / timestep-boundary record selection using one interpretation of the initialized clock for both the init coverage check and runtime selection; tests exercise the production clock-to-date logic including the initial startup call; existing CN initialization location retained (no init restructuring).

4. **Soil-layer mapping (§2.2).** Reframed as a general rule (file layer count = initialized `nlevdecomp`, ordered `1 … N`, axis identity/order verified, dims/depth derived from input, redundant fixed-count rejection removed at the contract level) with ABBY ten layers as the concrete instance. Current soil-layer configuration remains the validated configuration.

5. **Reusable site preparation (§3, new subsection).** Exporter/validator/generic template support ABBY, JERC, and other sites via data/config: dates/dimensions from source; site identity, source control-case identity, and normalization provenance from verified metadata or explicit inputs; hardcoded ABBY identity and personal paths removed from generic code/templates; source vs. target EFC treatment case distinguished (names need not match); ABBY example and reproduction records retained.

6. **Model scope and deferred work (§4.7, new).** CN/CTC, one site / one grid cell; preserve lignin-only intervention, depth/oxygen/timestep/non-lignin rates/diagnostics/CNP, default-OFF, and existing accelerated-spinup behavior with **no EFC-plus-spinup rejection added**.

## Explicitly deferred (recorded in §4.7 / §2.2)

- EFC spinup with climatological inputs (later phase).
- CENTURY, BeTR, FATES compatibility and new decomposition-mode guards.
- Regional/global forcing and spatial mapping.
- Alternative calendars, online Python–Fortran coupling, GPU validation, ensemble expansion.
- Missing-value metadata handling / imputation (finite + `[0,1]` checks remain).
- Physical-depth comparison vs. ELM, vertical interpolation/remapping, alternative-grid validation.

## Preserved (unchanged accepted architecture)

Lignin-only `t_scalar*w_scalar` replacement via `k_l3`/`i_litr3`; production startup-from-`finidat`; corrected DATM year alignment; full branch restart as the separate exact-continuation reference; accepted `efc_control` and original continuous control; frozen baseline SourceMods, validated forcing, restarts, executables, outputs; campaign-owned EFC SourceMods with `E3SM_Hu` unchanged; separate case/build/run directories; EFC-OFF equivalence before EFC-ON interpretation (§4.1–4.6).

## Diff review for contradictions

Reviewed the final diff. Confirmed: no fixed ABBY date/record/layer value is presented as a general requirement (all appear only in ABBY-instance, accepted-asset, or normalization-reference contexts); no new spinup restriction (states "no EFC-plus-spinup rejection"); no claim that alternative grids or decomposition models are supported (explicitly deferred/not claimed); no statement that the upcoming code correction or runtime validation has been completed. Heading numbering is coherent (§2.1–2.5, §4.1–4.7) and all `§` cross-references resolve.

## Confirmation

This task changed **documentation only** (`Implementation_Plan.md`, this report). No code, configuration, forcing, or tests were modified; no model case was created/built and no job submitted. The upcoming correction task (code + standalone/clock tests + isolated CPU build) is separate; ELM simulation validation remains a subsequent phase.

**Unresolved factual issue affecting implementation:** none identified. The one implementation-relevant note is that the clock-to-date interface already exists in the corrected code (`elm_time_manager::get_prev_date` for the beginning-of-interval date); the generalization to coverage-containment against the initialized clock segment, and the removal of the fixed-coverage/record constraints, will require corresponding reader/exporter/validator/test edits in the separate correction task.
