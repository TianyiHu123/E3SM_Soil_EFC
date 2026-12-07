# Operational handoff (not the campaign plan)

**Updated:** 2026-12-07 (06D-A historical pickle compatibility amendment accepted)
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

- **Phase 06C3-B accepted upstream:** `efc-model-refactor` commit `832920312e1fb3ef3f76f123ac1c4eabaeb4084b` and summary SHA `943576ada874fa5b3434fa0ac6412ce803f18e8e6a1bc25bad86f7a126f85030` record 4,096/4,096 combined normalized members, four joint site references, 40 nondegenerate layer ranges, and zero failures. Upstream raw producer `e05aca3` and raw-identity correction `5f55cf6` remain separate identities.
- **Phase 06C3-C campaign forcing:** Plan v0.9 clarification commit `27482eda95e9af197923aa6490b4e8140e2f3875` distinguishes the generic exporter from campaign-side split/repetition and derives complete historical windows by site. The isolated operational attempt `efc-prediction/ensemble/06c3c_joint_v1/operational/attempt1` passed 4,096 original members and 8,192 exact-copy ELM files across ABBY/JERC/OSBS/SOAP. Jobs `62683381`–`62683384` all completed `0:0`; each site passed independent full-member/file readback. Root `forcing_summary.json` SHA is `a5216ec303eb1011605edb9e9314cb8c00f1f089cbb07a130c8e65fb114cdb4a`; `log/06c3c_forcing_summary.json` is the compact Git index and `log/06c3c_ensemble_forcing_preparation.md` records provenance and validation. No ELM, OLMT, SourceMods or upstream code was run/edited.
- **Phase 06C4 member/stage EFC pilot:** Campaign count-correction commit `2828e4e` derives finalization expectations from verified site schedules without touching the accepted 06C3-C attempt. OLMT commits `ab3d4b3` (strict original-member/stage forcing, fresh build, annual-only option) and `f36c805` (exact long-run hourly CF-unit arithmetic). Four-site manifest/input/config preflight and all focused tests passed. Isolated ABBY `NEON_ppe2_vertc_efc_l3s3_pilot/attempt1` built a new LITR3+SOIL3 executable and ran original `g00001,g00421` through 50-year 0201–0250 EFC final spinup and full 2018–2024 historical. The first final-stage batch `62689544` failed **after both model steps completed `0:0`** because OLMT's hourly postprocessing check accumulated clock roundoff; original historical `62689545` stayed blocked and was cancelled. Read-only diagnosis, one bounded OLMT fix, full raw 438,000-hour recheck, and same-input `--postproc_only` job `62690667` completed `0:0` without rerunning ELM. Historical job `62690696` then completed `0:0` with `afterok:62690667`. Independent full validator `62691764` and 37-variable native-schema check `62692025` passed; original selected source files remained unchanged. See `log/06c4_olmt_efc_ensemble_integration.md` and compact `log/06c4_pilot_validation.json` for exact evidence, hashes, metrics and the failed-job deviation. At the 06C4 closeout checkpoint, no 06D production root or jobs existed.

## Phase 06D accepted handoff

The owner-authorized 06D campaign is complete through validated compatible ELM outputs. The independent four-site publisher `62754014` completed `0:0` and published `EFC_ROOT/manifest/production_summary.json` SHA-256 `006bf17a7c171e47b8f13842eaa0815389ca68513e57b06f550b0a8e7e069c5e`. It accepts all 4,096 original PPE2 members across 8,192 final-spinup and historical member-stage runs, 204,800 physical annual h0 intervals, and all 151,552 expected historical per-variable products. All four site validators, compatible 1,024-row terminal C/N products, and protected-source after-checks passed. The new handoff root is `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3`; the original PPE2, native, accepted forcing, pilot and scientific source roots remain protected.

ABBY production-compatible annual-only readiness members `g00237,g00819` completed in job `62720571`, passed independent gate `62722169`, and were retained without rerun by full final job `62733332`. Four clean final/historical pairs were ABBY `62733332→62733333`, JERC `62733338→62733339`, OSBS `62733342→62733343`, SOAP `62733362→62733363`; each historical job had same-site `afterok`. No model retry or archive was required. An ABBY audit-only source comparison bug caused job `62733793` to fail after model/C/N acceptance; bounded correction commit `ab3eae14123919d83cd5018ac1ce961806443040` passed tests, corrected shared audit `62754001` passed, and the original unsatisfiable publisher was canceled before replacement `62754014`. Its evidence and exact code/script hashes are in `log/06d_efc_ensemble_production.md` and scratch manifests.

Use `log/06d_completion_summary.json` as the tracked compact index. Each site's `manifest/full_validation/validated_members.jsonl` maps original sample row and member ID to new 0251 terminal restart, annual coverage, historical member directory, all 37 hourly variable paths and their physical-hour coverage. The matching `spinup_preprocessing/<site>/<site>_spinup_preprocessing.nc` uses the original ordered 1..1,024 member coordinate and accepted soil1–4 C/N operator; its checksum is in the root summary and compact index. Historical dual-pool rate reconstruction was bounded to two selected members/site; the accepted 06C4 pilot remains the full 50-year hourly spinup-rate authority. The 50-year adjustment is fixed and does not establish equilibrium. Native 10+7 versus EFC 50+7 is a combined formulation-and-adjustment-duration comparison.

OLMT parser fix `448cc7f6be3cfc8a75319dd406f54c41f86acb36` and campaign 06D commits are local only. The approved plan remains v0.9 at `27482eda95e9af197923aa6490b4e8140e2f3875`; no plan amendment, surrogate training, MCMC or additional model comparison was made. Owner pushes to GitHub. The chronological report lists all production/review deviations, effective resource requests and measurements. Scientific comparison, surrogate development and calibration require separate authorization.

## Phase 06D-A additive historical pickle handoff

The accepted 06D production summary and physical-hour member NetCDFs remain
unchanged. Phase 06D-A enriched only the four canonical historical OLMT manager
pickles in `/pscratch/sd/t/tianyihu/elm-olmt-efc/pklfiles/`, using original
metadata-only bytes preserved under
`NEON_ppe2_vertc_efc_l3s3/06da_pickle_reconstruction/attempt1/input_metadata/`.
The standalone opt-in `reconstruct_ensemble_pickle.py` in OLMT rebuilt the
legacy PPE2 aggregate interface from validated member inputs: 1,024 original
members, the ordered 18-parameter design, 37 float64 `(61320,1024)` historical
arrays and the original fractional-year taxis at each site. The accepted
terminal C/N products are the corresponding downstream inputs.

The original PPE2 aggregate uses a native hour beginning
`2017-12-31 23:00` at array index 0 and omits the accepted final physical
hour. Its taxis labels are one hour later than each aggregate value's physical
interval start. The EFC native h1 tape retains that early hour, and the owner
directed preserving original PPE2 value ordering. The accepted EFC per-variable
NetCDFs retain their full physical 2018–2024 window. This one-hour label
offset is explicit in the 06D-A report and in the actual Iter019 adapter
smoke evidence; downstream prepared target coordinates inherit the legacy
label convention.

Four independent validators compared all 9,293,168,640 aggregate variable
values against EFC source products and native first-hour records exactly, with
zero mismatches. Original PPE2 numerical regression covered four separated
members per site and all 37 fields exactly. The unmodified Iter019
source-to-prepared adapter consumed each staged site pickle and its accepted
terminal C/N file, verified all 1,024 members and 61,320 source hours, and
matched every prepared GPP/SR value in gC/m²/day for model window
`[720,61320)`. Shared-QOS publisher `62799913` completed `0:0` and atomically
promoted all four after byte-identical backups, read-only preflights,
full candidate hashes and canonical reopen checks. The 06D metadata-only
validator remains the original production gate; the new independent validator
is the enriched-output gate. See
`log/06da_historical_pickle_reconstruction.md` and
`log/06da_pickle_reconstruction_summary.json` for paths, hashes, jobs, tests
and source-protection evidence. No surrogate snapshot, training or MCMC was
run. Owner pushes the two final local commits after review.
