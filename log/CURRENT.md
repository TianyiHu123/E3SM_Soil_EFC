# Operational handoff (not the campaign plan)

**Updated:** 2026-12-04 (06C3-A native source handoff prepared)
**Do not push.** Tianyi pushes to GitHub.

## Completed in this session

- **Phase 06A:** `Implementation_Plan.md` v0.6 and `log/06a_plan_update.md`. Campaign commit `5dc5348f4a69a8d5b0e771e8f75b3cf85062eff1`.
- **Phase 06B:** OLMT single-case EFC sidecar + compact `e3sm_error.txt` logging; two fresh ABBY historical cases through OLMT; exact OFF/ON reproduction. OLMT commits `d501fcc` (interface) and `d25b76a` (trans-only `STOP_N`). Campaign evidence: `log/06b_olmt_singlecase_validation.md`.
- **Phase 06B2:** additional LITR3+SOIL3 EFC profile and matched ABBY 2019–2024 OFF/ON. Plan v0.7 `3acc580`; SourceMods/configs `f06ec9d`; run evidence in `log/06b2_l3s3_transient_validation.md`. Isolated executable SHA `e163e451…` (not the LITR3-only `0d4fad5a…`). OFF exact vs 06B OFF including restarts 2020–2025. Dual-pool ON formulas verified. Diagnostics in `figures/06b2_l3s3/{vs_off,vs_l3only}/`.
- **Phase 06B2 closeout:** bounded validation/provenance and flux-series diagnostics on the existing runs (`log/06b2_l3s3_closeout.md`). Effective `lnd_in` + staged paramfile; `decomp_depth_efolding=0.33` m from ParamsShareInst pathway. ON acceptance is recorded K_LITR3/K_SOIL3 only. Fig08/09 daily–monthly fluxes including SR; Fig09b/09c add three-case daily and native-h1 hourly series. Closeout acceptance **PASS**. No new ELM jobs.
- **Campaign plan v0.8:** `Implementation_Plan.md` commit `1524e9c5fe14b10b709bbee367778d8f1f26c632` selects the accepted LITR3+SOIL3 profile for production and defines four-site native 10+7 preparation, followed by 50+7 EFC production. The plan is unchanged during 06C1.
- **Phase 06C1 implementation and ABBY pilot:** OLMT commit `4ba7b37241ea4dc48997c3e73ebb68446a77ff36` adds original-member final-spinup branch initialization, selected-member handling, dependent historical startup, stage-specific history/postprocessing, and stricter manager completion checks. Four-site original PPE2 checkpoint inventory and the two-member ABBY pilot are in `log/06c1_olmt_ensemble_spinup_extension.md` and adjacent JSON records. Corrected pilot jobs `62408633` (final, 00:03:36) and `62408634` (historical, 00:04:43, `afterok`) both completed; full audit **PASS** for original `g00001`/`g00237` rows, component transitions, annual C/N, 87,600 spinup driver hours, and all 37 historical 61,320-hour products.
- **Phase 06C2 four-site native preparation:** OLMT commits `b66905d`, `bb0ce9a`, `6617033`, `d0890c6` cover production safeguards, original PPE2 packing, strict timeout recovery and workflow documentation. The stricter ABBY pilot re-audit and JERC/OSBS/SOAP native branch smokes passed. The first production attempt timed out because an explicit full-node memory request serialized member steps; a reviewed two-node/512-task retry without explicit memory completed. The chronological `log/06c2_native_ensemble_preparation.md` records all attempts, job IDs and final acceptance. `log/06c2_completion_summary.json` points to the complete scratch per-member inventories.

- **Phase 06C3-A native handoff:** The accepted 06C2 summary and all four inventory digests were verified before reading 4,096 original member records. A new read-only audit checked per-member identity, source/product paths and metadata; representative nonconsecutive NetCDF headers and physical bounds were probed at each site. `06c3_handoff/<site>/members.csv` and `site_handoff.json` are the scratch handoff. `log/06c3a_handoff_summary.json` carries their hashes, and `log/06c3a_upstream_handoff.md` defines the two-segment input and combined-product contract. All four static surface/NEON inputs loaded with the reviewed upstream loader. No EFC, ELM, or prediction jobs were started. OLMT documentation commit `feba145751bc6917b054768e1416345d1c8e081b` amended the quick start and recovery guidance without functional code changes.

## Phase boundary

06C2 remains complete: **ABBY, JERC, OSBS and SOAP each passed 1,024/1,024 original members**, with all eight owner-approved retry model jobs and four corrected shared-QOS validators at `COMPLETED 0:0`. The archived first attempts and failed validator records remain in campaign scratch. `log/06c2_completion_summary.json` contains the compact four-site identities and hashes; full per-member output handoff records are at `06c2_native/<site>/manifest/validated_members.jsonl`. Accepted `runs/` storage is about 1.337 TB. The 06C1 pilot, original PPE2, pinned source and approved plan remain untouched. 06C3-A has completed the native-data handoff. Independent 06C3-B/C development and 06C4/06D EFC-ON work require separate phase authorization.

The accepted LITR3-only and LITR3+SOIL3 SourceMods profiles, the pinned scientific source, and original PPE2 data remain untouched. The original PPE2 has no native 2019 ELM restart; 06C1 branches from the original 0201 final-spinup state and starts its historical segment from the new 0211 land restart.

## Do not

- Edit `efc-model-refactor` from this track.
- Modify accepted LITR3-only EFC SourceMods, E3SM, original controls, or the frozen ABBY Option A file.
- Submit duplicate 06C2 site jobs, bypass a failed `afterok` predecessor, or start 06C3/06C4/06D before the separate phase authorization.
- Push local commits; Tianyi pushes to GitHub.
