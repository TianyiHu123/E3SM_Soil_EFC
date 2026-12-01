# Operational handoff (not the campaign plan)

**Updated:** 2026-11-30 (06B2 closeout)  
**Do not push.** Tianyi pushes to GitHub.

## Completed in this session

- **Phase 06A:** `Implementation_Plan.md` v0.6 and `log/06a_plan_update.md`. Campaign commit `5dc5348f4a69a8d5b0e771e8f75b3cf85062eff1`.
- **Phase 06B:** OLMT single-case EFC sidecar + compact `e3sm_error.txt` logging; two fresh ABBY historical cases through OLMT; exact OFF/ON reproduction. OLMT commits `d501fcc` (interface) and `d25b76a` (trans-only `STOP_N`). Campaign evidence: `log/06b_olmt_singlecase_validation.md`.
- **Phase 06B2:** additional LITR3+SOIL3 EFC profile and matched ABBY 2019–2024 OFF/ON. Plan v0.7 `3acc580`; SourceMods/configs `f06ec9d`; run evidence in `log/06b2_l3s3_transient_validation.md`. Isolated executable SHA `e163e451…` (not the LITR3-only `0d4fad5a…`). OFF exact vs 06B OFF including restarts 2020–2025. Dual-pool ON formulas verified. Diagnostics in `figures/06b2_l3s3/{vs_off,vs_l3only}/`.
- **Phase 06B2 closeout:** bounded validation/provenance and flux-series diagnostics on the existing runs (`log/06b2_l3s3_closeout.md`). Effective `lnd_in` + staged paramfile; `decomp_depth_efolding=0.33` m from ParamsShareInst pathway. ON acceptance is recorded K_LITR3/K_SOIL3 only. Fig08/09 daily–monthly fluxes including SR; Fig09b/09c add three-case daily and native-h1 hourly series. Closeout acceptance **PASS**. No new ELM jobs.

## Join condition for Phase 06C (not started)

This track supplies a validated OLMT single-case EFC interface, compact logging, and a **reviewed-but-not-selected** LITR3+SOIL3 sensitivity. Track A (`efc-model-refactor`, other session) supplies exporter-ready normalized member products and one frozen normalization reference. The ensemble implementation profile (LITR3-only vs LITR3+SOIL3) follows review of 06B2. After that choice and Track A pass review, 06C will add exporter metadata passthrough, join by original `member_id`, extend OLMT ensemble external initialization, and run a small paired ensemble pilot.

PPE2 inventory (`log/06a_plan_update.md`): 1024 members, original IDs `g00001`–`g01024`, no native 2019 ELM restarts (transient end 2025-01-01 only). Native-bridge replay is ensemble prep, not a 06B2 issue.

## Do not

- Edit `efc-model-refactor` from this track.
- Modify accepted LITR3-only EFC SourceMods, E3SM, original controls, or the frozen ABBY Option A file.
- Remove the ensemble external-initialization guard until 06C implements member-specific init.
- Start ensemble, surrogate, or MCMC work before the 06B2 profile decision.
