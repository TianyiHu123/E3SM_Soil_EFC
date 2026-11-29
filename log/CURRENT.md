# Operational handoff (not the campaign plan)

**Updated:** 2026-11-29  
**Do not push.** Tianyi pushes to GitHub.

## Completed in this session

- **Phase 06A:** `Implementation_Plan.md` v0.6 and `log/06a_plan_update.md`. Campaign commit `5dc5348f4a69a8d5b0e771e8f75b3cf85062eff1`.
- **Phase 06B:** OLMT single-case EFC sidecar + compact `e3sm_error.txt` logging; two fresh ABBY historical cases through OLMT; exact OFF/ON reproduction. OLMT commits `d501fcc` (interface) and `d25b76a` (trans-only `STOP_N`). Campaign evidence: `log/06b_olmt_singlecase_validation.md`, `log/06b_comparison_summary.json`, `log/06b_execution_manifest.json`.

## Join condition for Phase 06C (not started)

This track supplies a validated OLMT single-case EFC interface and compact logging. Track A (`efc-model-refactor`, other session) supplies exporter-ready normalized member products and one frozen normalization reference. After both pass review, 06C will add exporter metadata passthrough, join by original `member_id`, extend OLMT ensemble external initialization, and run a small paired ensemble pilot.

PPE2 inventory (`log/06a_plan_update.md`): 1024 members, original IDs `g00001`–`g01024`, no native 2019 ELM restarts (transient end 2025-01-01 only). Native-bridge replay is ensemble prep, not a 06B issue.

## Do not

- Edit `efc-model-refactor` from this track.
- Modify accepted EFC SourceMods, E3SM, original controls, or the frozen ABBY Option A file.
- Remove the ensemble external-initialization guard until 06C implements member-specific init.
- Start surrogate/MCMC work.
