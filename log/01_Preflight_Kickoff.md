# Codex Kickoff — Phase 01: ABBY EFC-Lignin Preflight

You are working in the campaign root:

`/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`

**First action:** Read `Implementation_Plan.md` in its entirety. Treat it as the campaign-level specification and keep it unchanged. Your assignment is **Phase 01, inspection and documentation only**. Do not begin Phase 02 or create simulation cases.

## Goal

Produce a fact-checked, implementation-oriented preflight report at **`log/01_preflight.md`** that enables us to choose the exact control-clone/restart approach and EFC reader architecture before any source edits or Slurm submissions.

## Scope and known inputs

The original control is `ABBY_ctrlvertsoc`, historical `I20TRCNPRDCTCBC`, **2018–2024**, 7 years, with vertical soil carbon enabled; this case used the original `clm_params_c211124.nc` and existing `SourceMods/control`. The existing EFC results are in:

`/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ctrlvertsoc/operational/attempt3`

Most relevant file:

`scalar_comparison/ABBY_ctrlvertsoc_lignin_vs_scalars.nc`

Original control model run directory:

`/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrl/ctrlvertsoc/ABBY/ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/run`

Original source checkout:

`/global/homes/t/tianyihu/E3SM_Hu`

Original control SourceMods in OLMT config:

`/global/homes/t/tianyihu/E3SM_Hu/case_run/Scripts/SOIL_project/SourceMods/control`

This campaign already has local user-copied overrides in:

`SourceMods/control-efc/src.elm/` (`CNStateType.F90`, `ColumnDataType.F90`, `DecompCascadeCNMod.F90`). Preserve these as-is.

**Important confirmed constraint:** The original control does **not** have a 2019-01-01 restart. The intended next task is to clone the original historical control, run the full **2018–2024** period with yearly restart retention, and use the **2019-01-01** checkpoint to start a separate **2019–2024** EFC treatment. Do **not** run this now.

## Inspect and report

1. **Current workspace and source provenance** — List relevant current directories and files; determine E3SM HEAD SHA/branch/dirty status; identify which source and configuration the original control actually used. Compare the copied `SourceMods/control-efc/src.elm/` against the original control SourceMods and upstream ELM, especially vertical-soil-carbon fixes. Identify any mismatches. Do not overwrite the copied files.
2. **Historical control setup and restart path** — Inspect original `.cfg`, OLMT scripts, generated CIME case, `env_run.xml`, `env_build.xml`, `user_nl_elm`, `CaseDocs`, `rpointer*`, and actual restart/initialization files where present. Identify exactly how 2018 historical starts from final spinup. Determine how to clone **only the historical case**, preserving original source/forcing/surface/parameters, producing **one restart per year and retaining all intermediates**. Analyze any archive/purge behavior and reference-case relocation needs. State exact verified or proposed CIME variable values and commands, clearly labeling suggestions as *not executed*.
3. **Baseline reproducibility** — Define a practical numerical comparison between the newly cloned full 2018–2024 control and the old `ABBY_ctrlvertsoc` output: key fluxes, carbon pools, `K_LITR3`, temperature/moisture scalars, `TSOI`, `H2OSOI`, and where available `TOTSOMC/TOTSOMN`. Identify any file/diagnostic availability gaps.
4. **EFC forcing verification** — Inspect the attempt3 comparison NetCDF and original predictions: variable names/shapes/order/depth units, min–max numerical range and missing values, date origin and Gregorian leap-year gaps, 2019–2024 complete no-leap coverage. Describe exact conversion needed to a new ELM-ready `noleap` NetCDF (`efc_lignin_scalar(time,levdcmp)`), preserving `lignin_mean_minmax` values. Do not generate the file yet.
5. **ELM implementation architecture** — Inspect the *actual checked-out* `DecompCascadeCNMod.F90` and related `init_decompcascade_cn`, `decomp_rate_constants_cn`, ELM time manager, native namelist processing and `SourceMods` compilation mechanism. Locate where `k_l3` / `i_litr3` uses `t_scalar*w_scalar` and ensure other pools can be left unchanged. Compare (a) dedicated lightweight `efc_lignin.nml` to (b) full `elm_inparm` support; recommend the lowest-risk design for this branch. Check how a new `EfcLigninForcingMod.F90` would compile and how/where small NetCDF data should be loaded safely relative to MPI, OpenMP and OpenACC. Explicitly identify risks rather than writing code.
6. **Campaign directory layout** — Confirm existing user-created folders. Recommend final path/name for control and EFC run roots, CIME case roots, separate baseline SourceMods, scripts, reports and generated EFC forcing. Check compatibility with OLMT `caseroot`, `runroot` and `srcmods` rather than assuming layout works.
7. **Sequence and risks** — Recommend whether to perform EFC-file export or historical-control reproduction first after preflight; give blockers, a minimal safe sequence for the next phase, and any *proposed* changes to `Implementation_Plan.md` that require owner approval.

## Working constraints

- **Read-only**, except create/update the single report `log/01_preflight.md`. Do **not** modify `Implementation_Plan.md`, source files, configs, Python files, case scripts, existing NetCDF data, or source repositories. Do not rename/delete/copy large simulation data.
- **No Slurm submissions, no builds, no model executions, no parameter edits, no automatic case creation**, and no long EFC inference jobs. Inspection commands such as `ls`, `find`, `git status/log/diff`, `rg`, `grep`, `sed`, `head`, `ncdump -h`, `ncks`, or lightweight Python read-only checks are allowed. Avoid altering Git state (`git checkout`, `pull`, `fetch`, `reset`, etc.).
- Do not assume that current files, timestamps, or configurations match the uploaded metadata; **check on Perlmutter** and mark verified versus inferred facts.
- Do not edit root plan for a routine finding. Place potential campaign-level amendments in the report for review.
- If a necessary file is missing or inaccessible, document the blocker and what can be inferred safely; do not guess or attempt a workaround that changes production assets.

## Required `log/01_preflight.md` sections

1. Executive findings and recommendation
2. Paths, files and source revision table (**verified / missing / unverified**)
3. SourceMods differences and impact on EFC implementation
4. Historical-control clone strategy and annual restart retention (not executed)
5. Existing EFC data verification and no-leap conversion design (not executed)
6. Proposed ELM reader/namelist/code integration (not implemented)
7. Validation criteria and known risks/blockers
8. Recommended next phase and proposed changes, if any, to the campaign plan
9. Read-only commands actually executed and important evidence

At the end, **stop and report the path to `log/01_preflight.md`**. Do not implement or submit anything. The owner will share the report for review and approve the next task separately.
