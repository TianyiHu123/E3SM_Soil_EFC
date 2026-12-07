# Phase 06D-A — historical pickle reconstruction and PPE2 compatibility

## Scope and starting state

This additive amendment reconstructs the four accepted EFC historical OLMT
manager pickle `output` dictionaries from the validated per-member h1 NetCDF
products. It does not change Phase 06D model results or its metadata-only
validator, plan v0.9, ELM, forcing, C/N preprocessing, or original PPE2 files.
The 06D root summary is
`/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3/manifest/production_summary.json`,
SHA-256 `006bf17a7c171e47b8f13842eaa0815389ca68513e57b06f550b0a8e7e069c5e`.
Initial clean HEADs were campaign `b0188b5b2907b525028a781b91989b11bd725d9a`
on `feature/efc-lignin` and OLMT
`448cc7f6be3cfc8a75319dd406f54c41f86acb36` on `feature/pmcpu-efc`.
The read-only original PPE2 OLMT worktree was clean at
`813321128e897db139593c517b4975d83036172d` on `pmcpu`. The unmodified
downstream Iter019 checkout in the amendment root is at
`502c362de12b110fb51e297d208e5cea483d3437`.

The isolated root is
`/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3/06da_pickle_reconstruction/attempt1`.
`input_metadata/initial_state.json` records authority hashes, worktree
identity, reference paths/stat metadata and all four original manager pickle
backups. Each backup was copied with metadata preserved, compared byte-for-byte
against its canonical pre-image, hashed and made read-only before any canonical
write. Original backup SHA-256 values are ABBY
`2db40e80e6faa0efd5b289cf08d688bf135cd1be0012d587fc0de32cef053917`,
JERC `10e312fd8e74961e6697ac5d2fce76b7ac8990a69ced36a195700781c5c43523`,
OSBS `2c360200faa1ce1d5c35ab3da5abf47061013d2f0ea372860c0f7615b692a58c`,
SOAP `a0ae447b33ed1fcae78bfd6ea68b6e79c8b91350962553d54e6595d519aabdf8`.

All four executed configs declare the same 37 direct h1 fields and 2018–2024
hourly postprocessing. The original `pmcpu` source at the available reference
revision uses selected native values times `86400` for exact gC/gN/gP per-second
and mm/s units, identity otherwise, followed by float64 aggregate storage.
The original worktree HEAD reflog records checkout to `pmcpu` at
`813321128e897db139593c517b4975d83036172d` on 2026-11-19 20:21:19
PST, before the retained ABBY OLMT submission log dated 2026-11-20. No later
original-worktree HEAD transition is recorded, the worktree is clean now, and
the three inspected producer files match that commit byte-for-byte. Their
SHA-256 values are `manage_ensemble.py`
`02efc287867da0b9c54a380a1af63e12e4dc3c55c52bc05a7d4d2bb209a12e0d`,
`model_ELM/postprocess.py`
`5fbe4c593ffaf492ec45600f9f70e63a6368344754e8c54eb4bd8e74b009c758`,
and `manage_postproc.py`
`5e556511952ffa5d85b4b48029f66b204cea5e9c4580d5c6dab6fc914516f2bc`.
`model_ELM/postprocess.py` selects index 0 on each non-time axis and sets
fractional-year taxis from the configured start year. The strict per-variable
path intentionally leaves aggregate output empty. The original PPE2 reference
pickles and member products are accessible; numerical regression is a required
later gate.

The published Iter019 source-to-prepared adapter is
`development/three_stage_surrogate/slurm/iter019/run_iter019.py` in the
unmodified downstream checkout, SHA-256
`f6f33a739c99140670c0bd85ee07cdf6f10042cb0c389e1f8624f6991127f82e`.
Its `write_site()` consumes an historical pickle, ordered 18-parameter matrix,
spinup C/N file, original forcing and surface files. It validates the source
fractional-year axis, then writes GPP/SR as gC/m²/day with member-by-hour
coordinates. Iter019 selects model window `[720,61320)` from the complete
61,320-hour source. Actual adapter execution remains a required gate.

## Work in progress and gate discipline

The standalone opt-in OLMT utility, real-NetCDF focused tests, independent
all-value validator, original-reference regression and exact Iter019 adapter
smoke wrapper are uncommitted. Seven utility fixture tests and 25 existing
strict/per-variable tests passed under the approved Python 3.11 interpreter;
`git diff --check` passed. No canonical pickle has been replaced.

Read-only preflight job `62786584` used the retained original
`logs/preflight.sbatch` SHA-256
`ae9a94b98b895e101dfd0d42686b4b110f60fe01597d2bd120987e3fd52427d9`.
It failed `1:0` in ten seconds before any pickle load because the external
campaign script could not import `model_ELM`. The original logs and script
remain intact. First bounded retry `62787129` uses
`logs/preflight_retry1.sbatch` SHA-256
`a91f575636e27243b251014d5f0fe0721696e3fc186617c1caca4b7a62d2a142`,
adding `PYTHONPATH` for the OLMT implementation checkout and requesting
32 GiB directly under shared QOS. The earlier pending 64 GiB request had been
resource-adjusted to 32 GiB; the exact command and effective request are in
`input_metadata/preflight_resource_update.json`. The failure and retry are
in `input_metadata/preflight_retry_record.json`.

Retry `62787129` completed `0:0` in 00:10:47 on one shared-QOS CPU node
(effective 18 allocated CPUs/32 GiB after Slurm memory-based CPU adjustment;
batch MaxRSS 33,526,344 KiB). Its completed
`input_metadata/pickle_schema.json` SHA-256 is
`86ca82b12b04bcb44643718751f4be7ea4be69fb77857a2d495ea22d5e15f34c`.
All four sites passed the compact schema gate: each EFC historical manager
pickle is a roughly 994 kB protocol-4 `model_ELM.main.ELMcase` with empty
`output`, the original 18×1,024 sample matrix, 37 configured hourly fields,
2018–2024 window, `per_variable_only=True`, and ordered original
`g00001`–`g01024`/1–1,024 output labels. Each original PPE2 reference pickle
is about 18.587 GB, protocol 4, with exactly 37 float64 `(61320,1024)`
aggregate arrays and float64 `(61320,)` taxis; four sites share the expected
fractional-year first/last entries. This is a schema inspection, not yet a
numerical regression or EFC candidate acceptance.

Original numerical regression job `62788378` was submitted only after the
complete schema gate. Exact shared-QOS script
`logs/regress_original_four_sites.sbatch` SHA-256
`653d0427ac9fe0666d4733817b5bc31b8297565446f7768513d3a7df8ac2fc6a`
requests one node/task, four CPUs, 48 GiB, two hours, and uses a fresh Python
process per site. It compares nonconsecutive original members 1, 237, 819 and
1,024 across all 37 fields and every physical historical hour, preserving a
site report before moving to the next site. The regression code SHA-256 is
`9f06473a5ea83877fd6c54f7770ceeb22db575bfed4f0ad6577e15971270eff1`.
ABBY EFC probe, full builds, independent validation, actual downstream
ingestion, publication and final commits remain gated.

## Required scientific gate failed — stop before reconstruction

Original-PPE2 numerical regression job `62788378` failed `1:0` in 00:00:42
(shared QOS, one node/task, effective 26 CPUs/48 GiB, batch MaxRSS
26,462,560 KiB). It loaded the trusted ABBY original pickle and reached its
first source file, but `validate_hourly_product()` found only 61,319 physical
hours inside 2018–2024 in original `g00001/GPP.nc`, despite 61,320 source
records. No full numerical original-pickle regression was completed and no
report claiming one was written. The exact failed script, stderr and Slurm
accounting remain under `attempt1/logs/`.

Bounded read-only diagnosis is
`attempt1/validation/original_time_conflict.json`, SHA-256
`ca8e00815392ff43af878ab17f7bc15bbc75face897b11b3e0022d8955527bdf`.
At all four sites, original PPE2 `g00001` GPP **and** SR files begin with the
real interval 2017-12-31 23:00 to 2018-01-01 00:00 and end at
2024-12-31 22:00 to 23:00. The 61,320 records therefore contain one physical
hour before the configured window and omit its final 2024-12-31 23:00 to
2025-01-01 00:00 hour. The accepted EFC GPP/SR products at every site instead
span exactly 61,320 contiguous physical intervals from 2018-01-01 00:00 to
2025-01-01 00:00. The compact original-pickle probes at indices 0, 1, 719,
720 and 61,319 match those original native GPP/SR file values exactly after
legacy unit conversion for `g00001` at each site. Thus the original aggregate
array contents follow the one-hour-shifted original file while its fractional
year taxis labels indices as if they began at 2018-01-01 00:00. This establishes
the conflict without claiming a complete 37-variable numerical regression.

Reproducing the original aggregate sequence would assign a pre-window hour to
the first published EFC taxis slot and omit the accepted final hour. Using the
accepted physical EFC sequence would differ by one hour from the original
PPE2 numerical reference at each output column. The Iter019 adapter infers
physical dates from taxis and selects `[720,61320)`, so it cannot detect this
legacy source/label offset by its existing axis check alone. The owner's
specified rule says to stop for review when an original convention conflicts
with validated physical-time coverage or would silently introduce invalid
data. This is that conflict. No EFC pilot, full candidate, downstream
ingestion, canonical replacement, accepted scratch manifest, or final commit
was run. Original Phase 06D evidence and accepted scientific products remain
unchanged. A new owner decision on the intended time semantics and downstream
compatibility criterion is required before reconstruction may resume.

Post-failure read-only protection audit
`attempt1/validation/blocked_protection_check.json` SHA-256
`75f3696518e7822eedb4af3d23118943d352c49ac2643a46cc07c4625d95bdc1`
rehashed the four unchanged canonical EFC metadata-only pickles against their
byte-identical read-only backups, verified 12 accepted small config/validation/CN
files and the Phase 06D root summary unchanged, and checked original reference
pickle size/mtime unchanged. It did not rehash all scientific NetCDF payloads
and makes no such claim. No Phase 06D-A job remains active.

## Owner-directed continuation: inspect the native pre-window hour

The owner subsequently directed a conditional compatibility resolution: if
the current EFC model outputs retain the original one-hour-early value, follow
the original pickle's value ordering even though its taxis labels are shifted;
otherwise use the accepted physical-hour data with the old fractional-year
taxis. This direction resolves the previous stop condition for a validated
legacy-order reconstruction. The original failed regression and its evidence
above remain historical facts; no claim of an accepted candidate is made here.

Initial read-only inspection of the retained native EFC 2018 h1 files for
`g00001` at ABBY, JERC, OSBS and SOAP found a real first interval
`2017-12-31 23:00 → 2018-01-01 00:00`, followed by the accepted first
`2018-01-01 00:00 → 01:00` interval. The early record has readable GPP and SR
values, including nonzero GPP at ABBY and SOAP. Each accepted per-variable
product starts with the second native record and includes the final physical
`2024-12-31 23:00 → 2025-01-01 00:00` interval. Reconstructing the legacy
61,320-value sequence therefore requires native h1 record 0 plus the first
61,319 accepted per-variable records, leaving the accepted final hour out of
the aggregate while keeping it unchanged in its NetCDF product. The legacy
fractional-year taxis begins at 2018 and is one hour later than the aggregate
values' actual physical interval starts; numerically it matches each native
interval's end timestamp. The Iter019 source adapter interprets that same
fractional-year value as the start of an hourly forcing/model key, so its
prepared GPP/SR time coordinates inherit the one-hour label offset. This is
an explicit compatibility
convention, not a claim that the pre-window hour lies in the configured
historical window. Full-field, all-member source validation and the adapted
independent gates are required before any candidate can be accepted.

Representative native-source audit job `62789649` completed `0:0` in
00:00:18 under shared QOS (one node/task, four requested CPUs, 8 GiB;
short-job batch MaxRSS sampling reported `0`, so no measured peak is claimed).
Exact launcher `attempt1/logs/audit_early_hour.sbatch` SHA-256 is
`e61c86aeb7782a3532cdbd583a72251573afff302cd9137362fcde6c17c7652f`;
executed audit source SHA-256 is
`1c9c4a5225789944ade6d7caa907d5ba58ebac28fc33e173d76691bace596ece`.
`attempt1/validation/early_hour_representatives.json` SHA-256
`6876f0b95f361eec0a91d7ce9b283086f76e5484b8f681a2f08e3dd6ed4ce510`
records four original IDs (`g00001,g00237,g00819,g01024`) per site, all
37 selected direct fields per member, 16 native first-h1 file hashes, finite
pre-window values and **592/592 exact native-record-1 to accepted-product-0
bridges**. The first native interval is one real hour before the configured
window at every representative. This is representative readiness, not a
full-population source audit.

The owner-directed original PPE2 regression uses a separate source file,
`scripts/regress_06da_original_legacy.py` SHA-256
`97e950e20136ba57325d8adb7002c5e936316adb4692f1fa21191e0dbbe1d33d`.
It validates every original per-variable file's 61,320 contiguous noleap
intervals from one hour before the configured start to one hour before its
end, then compares all selected original values to the original aggregate
by exact original column. It leaves the earlier strict-window failure intact.
Shared-QOS job `62789971` was submitted from exact
`attempt1/logs/regress_original_legacy.sbatch` SHA-256
`9d4bde45137b722c989243f6f2a478db463ed692709e2f0ca04f06a56d7d743e`;
it requests one task/node, four CPUs, 48 GiB and two hours, with a separate
process per site. Results remain pending.

Original legacy-axis reference regression `62789971` completed `0:0` in
00:04:27 on shared QOS (one node/task, four requested CPUs, 48 GiB;
Slurm allocated 26 CPUs because of the memory request). Its batch MaxRSS was
45,628,488 KiB. The sequential site reports are
`attempt1/validation/original_{ABBY,JERC,OSBS,SOAP}_legacy_regression.json`,
SHA-256 respectively `df08645412f81ab4ead434629a40f4f70ba6eaafeb876664383ee0375647a0ea`,
`85e2b8aa5b0e6df8391cf1fc043c2a5da04fbec02160bcd35fe665e1df6ade5a`,
`14843bf1e0b3ea60e050700eb02387b1c6138968f25f84a3d782c082a353c529`,
`6521fbb4368944d04bd392cc30531e10d33df2bb2d7b241fe791734abe7894b7`.
Each report verifies 61,320 contiguous original noleap intervals beginning
one hour before 2018, exact `(time, member)` float64 shape and fractional-year
taxis, and 9,075,360 values (four separated IDs × 37 variables × 61,320
hours) against the original producer's saved per-variable NetCDFs. All
36,301,440 original-reference comparisons matched exactly, with zero maximum
absolute difference. This is a bounded numerical reference, not an all-member
original PPE2 regression.

Read-only source hash job `62790351` completed `0:0` in 00:00:10 on shared QOS.
`attempt1/input_metadata/representative_sources_before.json`, SHA-256
`2cbcd3afa0c87fe549ab36dd5d6badcb1a97e116fba68496363b0544f57946dc`,
records targeted accepted EFC and original PPE2 source hashes for the same
representative member set. The audit does not claim a full bulk rehash. After
these gates passed, ABBY four-member/all-variable shifted-hour probe job
`62790628` was submitted under shared QOS from retained
`attempt1/logs/probe_ABBY.sbatch`; its independent result remains pending.

ABBY pilot job `62790628` completed `0:0` in 00:01:09 on shared QOS
(one node/task, four requested CPUs, 8 GiB; Slurm allocated six CPUs;
batch MaxRSS 458,868 KiB). The tool reported four ordered separated members,
61,320 hours, all 37 fields and the explicit `legacy-ppe2-shifted` mode in
`attempt1/validation/probe_ABBY.json` SHA-256
`bac2d5530901498f589adf7f989518d16a7ffcb42892b42c78b15f5181f6cc7e`.
The independent direct-NetCDF checker compared three probes per member and
field, 444 selected values in total, with zero exact mismatches; its report is
`attempt1/validation/probe_ABBY_independent.json` SHA-256
`2f873da5cfa0806504aa500c6768ef0260b67622e382ee172402606fc075d093`.
This is a pilot and does not substitute for the full 2,323,292,160-value
ABBY check.

The uncommitted executed implementation and job scripts were fingerprinted
in `attempt1/input_metadata/executed_file_fingerprint_prebuild.json`, SHA-256
`1e96b9485b244d2c91b505bd62570ae6d3ae669303a66938929395126f5196c5`.
Current source matched that fingerprint before the full build. Shared-QOS
`sbatch --test-only`, storage quota, fresh candidate path and absence of
conflicting active 06D-A jobs were checked immediately before full ABBY build
job `62790828` was submitted from `attempt1/logs/build_ABBY.sbatch`. It
requests one node/task, eight CPUs, 64 GiB and four hours; no canonical pickle
has been changed. The full candidate and independent validator remain pending.

To avoid a separate scheduler wait while preserving the required gates, the
ABBY independent all-value validator was submitted as shared-QOS job
`62791008` with `afterok:62790828`. The exact retained script is
`attempt1/logs/validate_ABBY.sbatch`. The actual unmodified Iter019
source-to-prepared adapter smoke was submitted as shared-QOS job `62791020`
with `afterok:62791008` from `attempt1/logs/smoke_ABBY.sbatch`. These jobs
cannot run after a failed predecessor; each report and result still requires
explicit review. No other site build or canonical promotion has been queued.

Full ABBY build job `62790828` completed `0:0` in 00:13:34 on shared QOS;
Slurm allocated 36 CPUs for the eight-CPU/64-GiB request and recorded batch
MaxRSS 46,018,492 KiB. The staged protocol-4 candidate
`attempt1/staging/ABBY/ABBY_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC.pkl`
is 18,587,881,800 bytes, SHA-256
`de160427c3ddb29d48302e5c7d68a3d17895f42eafd2778f89e7808ec0079e0f`.
Build report `attempt1/validation/ABBY_reconstruction.json`, SHA-256
`73364626c88ad295da6c0450340978b69b26cdbbd64a391cf63606fe158358a4`,
records 1,024 ordered original IDs, 37 fields, 61,320 hours and 1,024 verified
native early-source identities under `legacy-ppe2-shifted` mode. Its reported
process maxrss was 36,582,404 KiB; Slurm's batch measurement is retained as
the allocation-wide peak. This remains a staged candidate pending the separate
all-value readback and actual downstream adapter gate. The canonical ABBY
manager pickle is unchanged.

Independent ABBY all-value validator job `62791008` completed `0:0` in
00:16:17 on shared QOS, with 36 allocated CPUs and batch MaxRSS
52,842,308 KiB under its 64-GiB request. Its report
`attempt1/validation/ABBY_independent.json`, SHA-256
`6b4eb19ee2b1472e31b2a720018dc9b22189a7338e3214dc959169a2e3f6eac7`,
reopened the staged candidate separately from the build, compared unchanged
case metadata with the byte-identical archived original, checked all 1,024
native early hours and accepted-product bridges, and compared all 37 variables
for all 1,024 ordered members and 61,320 hours. All **2,323,292,160**
aggregate values matched independent source calculations exactly: zero
mismatches for every variable and zero maximum absolute difference. The
candidate remains staged pending the actual Iter019 adapter gate; no
canonical pickle has been replaced.

Actual Iter019 ABBY source-to-prepared adapter job `62791020` completed
`0:0` in 00:01:14 on shared QOS (36 allocated CPUs, 64 GiB requested,
batch MaxRSS 20,230,132 KiB). It invoked the unmodified
`development/three_stage_surrogate/slurm/iter019/run_iter019.py` `write_site()`
from the pinned read-only checkout, SHA-256
`f6f33a739c99140670c0bd85ee07cdf6f10042cb0c389e1f8624f6991127f82e`,
with the ABBY staged candidate and accepted C/N product. Disposable prepared
output is `attempt1/staging/ABBY/ABBY_iter019_compatibility.nc`,
436,599,984 bytes. Report `attempt1/validation/ABBY_iter019_smoke.json`,
SHA-256 `3d5044c8475b5a6004e80fe676f57077b4a3c063d781afedac3da897dce3374f`,
records all 1,024 members, all 61,320 source hours, ordered 18 parameters,
matching C/N member coordinates and values, model window `[720,61320)`
(60,600 hours), and per-day GPP/SR units. Both targets matched all
62,791,680 prepared values each against the validated aggregate exactly,
zero mismatches and zero maximum difference. The prepared time labels inherit
the documented one-hour legacy source/label offset; the adapter itself does
not discover physical interval starts. This is successful interface
compatibility under the owner's explicit convention, not a correction of the
legacy clock. ABBY remains staged pending four-site readiness and controlled
canonical publication.

After ABBY's three gates passed, JERC was submitted as the next sequential
site. Shared-QOS full build job `62793562` uses
`attempt1/logs/build_JERC.sbatch` SHA-256
`e3413c409d93c72a2add58b36f7dfab2fd036398c94f40821d523809559b3e69`.
Independent validator job `62793563` uses
`attempt1/logs/validate_JERC.sbatch` SHA-256
`4704cf6f939f39c06f6367fc014cb0795225d763a8e83758f0597b7478b7eecb`
with `afterok:62793562`; actual Iter019 adapter job `62793572` uses
`attempt1/logs/smoke_JERC.sbatch` SHA-256
`ac3aca59ed6b9dd67a5469d45b5d0c1037b1439932f24ad8a5abd4188000bf02`
with `afterok:62793563`. Each requests one shared CPU node/task, eight
CPUs, 64 GiB and four hours; all three generated requests passed
`sbatch --test-only`. Pre-submission storage/inode quota, fresh JERC paths,
absence of active competing amendment jobs, and frozen executed source hashes
were rechecked. No OSBS/SOAP build or canonical publication has been queued.

JERC full build job `62793562` completed `0:0` in 00:19:31 on shared QOS,
with 36 allocated CPUs and batch MaxRSS **67,064,072 KiB** under the 64-GiB
request. Its live cgroup reading stayed near the cap for much of the source
scan but the process completed without OOM. This is little headroom for later
site builds and motivates a larger measured shared-QOS memory request for
OSBS/SOAP if JERC's downstream gates pass. Staged protocol-4 candidate
`attempt1/staging/JERC/JERC_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC.pkl`
is 18,587,881,800 bytes, SHA-256
`ea163eab87e429e6d6c7b1679332f08af0a33339a2981fe05b7b83ac75016f01`.
Build report `attempt1/validation/JERC_reconstruction.json`, SHA-256
`7594ff059cfacadf710de8cd7b18d650eed01d12bf2d4e4cfefd9a4be3f3ebf9`,
records all 1,024 original member IDs and native early-source identities,
all 37 fields, 61,320 hours and explicit legacy mode. The dependent
independent all-value validator `62793563` is eligible; JERC is not yet an
accepted candidate or canonical publication.

JERC independent validator job `62793563` completed `0:0` in 00:14:08
on shared QOS, with 36 allocated CPUs and batch MaxRSS 52,494,088 KiB.
Report `attempt1/validation/JERC_independent.json`, SHA-256
`501de63d3cc27adeb5a30cf4b89c358479122cc2025347341a374056c07937ac`,
reopened the staged pickle separately and verified unchanged manager metadata,
original ordered IDs/rows and parameters, all 1,024 native early-source
bridges, noleap physical coverage in the accepted products, and every source
value. All **2,323,292,160** JERC aggregate comparisons across 37 fields
matched exactly, with zero mismatches and zero maximum absolute difference.
The actual Iter019 adapter job `62793572` is eligible but not yet complete;
JERC remains staged and unpromoted.

Owner resource review after JERC: `sacct` requested/allocated details for all
completed amendment jobs were saved as
`attempt1/logs/resource_allocations_completed.txt`. The submitted ABBY/JERC
full and smoke scripts explicitly requested eight CPUs, 64 GiB and a four-hour
walltime cap; Slurm's shared-node memory-to-CPU policy made `ReqCPUS=35` and
`AllocCPUS=36` for each. These were single-task Python processes with numerical
threads pinned to one. The four hours was an upper bound; observed full
build/readback elapsed times were 13–20 minutes and adapter smoke times
70–74 seconds. In particular the 64-GiB/four-hour adapter requests were
unnecessarily large for the measured 19.3–19.6 GiB peak. The unsubmitted
OSBS/SOAP scripts were changed after the owner's question to request four
CPUs and 90 minutes for 80-GiB build/readback jobs (JERC's 64-GiB build
reached 67,064,072 KiB, almost its 67,108,864-KiB cap), and four CPUs,
32 GiB, 30 minutes for actual adapter smoke jobs. Slurm will still allocate
more effective CPUs than explicitly requested when memory demands it. All
six revised scripts passed `sbatch --test-only`; none was submitted at this
point. Prior job scripts and accounting evidence remain unchanged.

Actual Iter019 JERC adapter job `62793572` completed `0:0` in 00:01:10
on shared QOS (36 allocated CPUs, batch MaxRSS 20,569,492 KiB). It used the
same unmodified pinned `write_site()` source with JERC's staged candidate
and accepted C/N file. Disposable prepared output
`attempt1/staging/JERC/JERC_iter019_compatibility.nc` is 426,184,373 bytes.
Report `attempt1/validation/JERC_iter019_smoke.json`, SHA-256
`0fd535b863fb4cd9d16de356f507a585c17f4d00aef2ed98fc61d219909a0497`,
records 1,024 members, 61,320 source hours, ordered 18 parameters, matching
C/N coordinates and values, model window `[720,61320)`, and per-day GPP/SR.
Each prepared target matched 62,791,680 validated aggregate values exactly;
all mismatch counts and maximum differences are zero. The historical
one-hour taxis/source-label offset remains explicit. JERC is a validated
staged candidate, not yet a canonical publication.

With ABBY and JERC fully accepted as staged inputs, OSBS was submitted next.
Shared-QOS build `62796367` uses revised
`attempt1/logs/build_OSBS.sbatch` SHA-256
`839e2972b6a776cb5dff0b1378ed5d6a4d4d629a7fa79198b76c69023bdf9e3b`;
independent validator `62796400` uses
`attempt1/logs/validate_OSBS.sbatch` SHA-256
`38a7384c12a2d7e68963d4b6d6c61567cbf57df26f0d506501eab75058362f13`
with `afterok:62796367`; actual adapter `62796403` uses
`attempt1/logs/smoke_OSBS.sbatch` SHA-256
`18bf374464724c8aaad53582e99e26c33937fb9ddc6fbe3e7ece4cb60bd11521`
with `afterok:62796400`. Build and readback request one task/node, four
explicit CPUs, 80 GiB and 90 minutes; adapter requests four CPUs, 32 GiB
and 30 minutes. Shared-QOS policy tests passed for all exact revised scripts.
Storage/inode quota, no active competing amendment jobs, frozen implementation
bytes, and fresh OSBS outputs were rechecked before submission. No SOAP
build or canonical promotion has been submitted.

The owner then asked to submit both remaining site job chains together.
SOAP was queued immediately while OSBS remained pending, with dependencies
that preserve the original bounded sequence and fail closed: SOAP build
`62796510` uses `attempt1/logs/build_SOAP.sbatch` SHA-256
`d96f30b87f0ddb576aaaee847709c391c02bb7f05cd6234a691cfde2ec5d2f96`
with `afterok:62796403` (OSBS actual adapter, itself after OSBS independent
validation); SOAP independent validator `62796512` uses
`attempt1/logs/validate_SOAP.sbatch` SHA-256
`ddbce6560538718e75e7ad7797e3344e6d62e8ff905679df03ebd5960bc0af9b`
with `afterok:62796510`; SOAP actual adapter `62796520` uses
`attempt1/logs/smoke_SOAP.sbatch` SHA-256
`bce0aeddc47ae22005bd1aceb7f14ac00bf734e1c04ebba14c1b0fe7770ef1d5`
with `afterok:62796512`. The scripts request the revised measured shared-QOS
envelopes (build/validate: four explicit CPUs, 80 GiB, 90 minutes; adapter:
four CPUs, 32 GiB, 30 minutes). All were policy tested before submission.
Fresh SOAP paths, storage/inode quota and frozen implementation digests were
checked. There are two site chains in the queue but no simultaneous site
writes: SOAP cannot start until OSBS's full three-stage gates complete.

Terminology clarification requested by the owner: `build_*` in retained
Slurm job names means **pickle reconstruction only** via the standalone
`reconstruct_ensemble_pickle.py`; it is not an ELM/model build or simulation.
`validate_*` independently compares the staged pickle with source NetCDFs.
`smoke_*` runs the existing Iter019 source-to-prepared adapter against the
staged pickle and accepted C/N input, writing only a disposable test NetCDF
under the amendment staging directory. Canonical `pklfiles/` publication is
a separate final action after all gates. No model compilation, ELM run, case
preparation, surrogate training or snapshot publication is part of these jobs.

The owner clarified that OSBS and SOAP pickle reconstruction may execute
concurrently because their site sources and staging destinations are disjoint.
This later direction supersedes the earlier cross-site sequential gate, while
each site's own build → independent all-value validation → actual adapter
`afterok` chain remains. The installed `scontrol` manual explicitly supports
clearing a pending job dependency with `Dependency=`. The only scheduler
mutation performed was
` scontrol update JobId=62796510 Dependency= `
for SOAP's pending reconstruction job. Read-back `scontrol show job` confirmed
SOAP build `62796510` has `Dependency=(null)`, SOAP validator `62796512`
retains `afterok:62796510`, and SOAP adapter `62796520` retains
`afterok:62796512`. OSBS's own dependencies remain unchanged. The two
reconstruction jobs may now run on separate shared nodes when capacity is
available; no canonical pickle is written by either job. Previous submitted
script bytes and their hashes remain the executed artifacts; the exact
post-submission dependency update is recorded here as scheduler provenance.

OSBS standalone pickle reconstruction job `62796367` completed `0:0` in
00:13:04 on shared QOS (44 effective CPUs for the four-CPU/80-GiB request,
batch MaxRSS 54,094,628 KiB; `TotalCPU=11:10.899`). Its protocol-4 staged
candidate `attempt1/staging/OSBS/OSBS_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC.pkl`
is 18,587,881,800 bytes, SHA-256
`eb390d7e838d840ac0b3f90070f0b1ac9d291e141de93dd71f674948632411ec`.
Build report `attempt1/validation/OSBS_reconstruction.json`, SHA-256
`cd5c7a5ff11ec48d914eee23952b5095d4f10150fb4a88695560856c7a810d22`,
records all 1,024 ordered original member IDs, all 37 fields, 61,320 hours,
explicit legacy source mode and all 1,024 native early-source identities.
The OSBS independent validator is now eligible. SOAP reconstruction was
running simultaneously on a distinct shared node, with separate inputs and
staging paths. Neither site is yet accepted for canonical publication.

SOAP standalone pickle reconstruction job `62796510` completed `0:0` in
00:13:34 on a separate shared CPU node while OSBS was completing its own
reconstruction (44 effective CPUs for the four-CPU/80-GiB request, batch
MaxRSS 39,219,268 KiB; `TotalCPU=10:56.486`). Staged protocol-4 candidate
`attempt1/staging/SOAP/SOAP_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC.pkl`
is 18,587,881,833 bytes, SHA-256
`5e628968d8c4c0c061ddb682b8842122118917544fd8d95b917893ef0ca7af3f`.
Build report `attempt1/validation/SOAP_reconstruction.json`, SHA-256
`7be857fe5d395bbc91659458293036c001d4fb2be940b3d911bc08b6586ddcb5`,
records all 1,024 ordered original IDs, 37 fields, 61,320 hours, legacy
source ordering and all 1,024 native early-source identities. The OSBS and
SOAP independent validators are eligible, but neither candidate is yet
independently accepted or published.

A final targeted protected-source hash audit was queued as shared-QOS job
`62797943` with `afterok:62796403:62796520`, so it cannot run unless both
OSBS and SOAP actual adapter gates pass. Exact launcher
`attempt1/logs/hash_sources_after.sbatch` SHA-256 is
`a572982a33cf67b13080492aeb552cde1865e4489093df66b7d8b1b0a04ad4d2`;
it requests one task/node, four CPUs, 8 GiB and 30 minutes, and passed
`sbatch --test-only`. The script compares targeted accepted EFC and original
PPE2 representative source file digests/size/mtime with the pre-amendment
record and writes a small report; it does not claim to bulk rehash every
unmodified native product. The report remains pending.

After SOAP and OSBS candidate writes succeeded, the owner asked for actual
allocation/efficiency details. The completed-job `sacct` record under
`attempt1/logs/resource_allocations_completed.txt` shows that the submitted
64-GiB/8-explicit-CPU build/readback/smoke jobs were allocated 36 effective
CPUs due to Slurm's shared-node memory-to-CPU rule, while the one-task Python
processes used roughly 2–2.4% of allocated CPU time for the two completed
pickle reconstructions. The current OSBS 80-GiB build was allocated 44 CPUs
for four explicit CPUs; this reflects memory, not parallel model work. The
user also clarified that the separate per-site process is needed for bounded
memory/validation, but concurrent site reconstructions are acceptable.

The two pending independent validators had originally been submitted with
80 GiB. Measured accepted ABBY/JERC independent readbacks peaked at
52,842,308 and 52,494,088 KiB under 64-GiB allocations, respectively.
Before either OSBS/SOAP validator started, the only job changes made were
` scontrol update JobId=62796400 MinMemoryNode=65536 ` and
` scontrol update JobId=62796512 MinMemoryNode=65536 `.
Read-back `scontrol show job` confirmed both retained their null/satisfied
build dependencies, `ReqTRES=cpu=4,mem=64G,node=1`, and 35 effective pending
CPUs (typically 36 allocated on a node). Their originally submitted script
bytes remain retained and unchanged; these exact post-submission updates are
part of execution provenance. Site-specific all-value and adapter gates are
unchanged.

OSBS independent all-value validator job `62796400` completed `0:0` in
00:13:57 on shared QOS after its pending memory request was reduced to
64 GiB (36 allocated CPUs, batch MaxRSS 29,963,448 KiB). Report
`attempt1/validation/OSBS_independent.json`, SHA-256
`79f11df472a992eab9668fbe0c4c8d4e040407f411ee2a8ae95bed8e1c60e016`,
verifies the unchanged original case metadata, ordered IDs/rows/parameters,
all 1,024 native early-source bridges, accepted physical-time bounds and
all 37 aggregate fields. All **2,323,292,160** OSBS source-derived values
matched the candidate exactly, zero mismatches and zero maximum absolute
difference. The actual OSBS Iter019 adapter job `62796403` is eligible;
OSBS remains staged and unpromoted. SOAP independent validation was running
concurrently on a separate node.

Actual OSBS Iter019 adapter job `62796403` completed `0:0` in 00:01:06
under the reduced 32-GiB shared-QOS request (18 effective CPUs, batch
MaxRSS 20,347,000 KiB). It invoked the pinned unmodified source-to-prepared
`write_site()` implementation with the staged OSBS candidate and accepted
C/N product. Disposable prepared output
`attempt1/staging/OSBS/OSBS_iter019_compatibility.nc` is 426,124,733 bytes.
Report `attempt1/validation/OSBS_iter019_smoke.json`, SHA-256
`a6ba709232bdd471cb7d2a3977f9f2621ba954ae3f2fe9e1b20d9a00e042efd7`,
records all 1,024 members, all 61,320 source hours, matching ordered 18
parameters and C/N member coordinates/values, model window `[720,61320)`,
and GPP/SR in gC/m^2/day. Each prepared target matched all 62,791,680
validated aggregate values exactly; zero mismatches and maximum differences.
The original PPE2 one-hour source/taxis offset is explicitly recorded.
OSBS is ready as a staged candidate, pending four-site publication readiness.

SOAP independent all-value validator job `62796512` completed `0:0` in
00:14:11 on shared QOS after its pending request was right-sized to 64 GiB
(36 effective CPUs, batch MaxRSS 42,654,060 KiB). Report
`attempt1/validation/SOAP_independent.json`, SHA-256
`594f9ef8ec1d240ae66048a0a2780f254be7745a0bbfcf7b30225a9bfe9fe69f`,
verifies unchanged manager metadata, ordered original IDs/rows/parameters,
all 1,024 native early-source bridges and accepted physical bounds. All
**2,323,292,160** SOAP aggregate values matched independent source
calculations exactly, with zero mismatches and zero maximum difference.
The four independent site validators have now compared a combined
**9,293,168,640** aggregate values without a mismatch. SOAP remains staged
pending its actual Iter019 adapter job `62796520`, and the final targeted
source hash audit remains held until both remaining adapters pass.

Actual SOAP Iter019 adapter job `62796520` completed `0:0` in 00:01:26 on
shared QOS (18 effective CPUs for the four-CPU/32-GiB request, batch MaxRSS
20,848,820 KiB). It ran the pinned `write_site()` source-to-prepared adapter
on the staged SOAP pickle and accepted C/N input. Disposable prepared output
`attempt1/staging/SOAP/SOAP_iter019_compatibility.nc` is 419,426,086 bytes.
Report `attempt1/validation/SOAP_iter019_smoke.json`, SHA-256
`907df7a615ec3a76b0f8ff10298d96008914f39ee5e02c1b4f1480806c88ebc8`,
records the original 1,024 members, 61,320 source hours, 18 ordered
parameters, matching C/N member coordinates, and model window `[720,61320)`.
All 62,791,680 prepared GPP and all 62,791,680 SR values match the validated
aggregate exactly in gC/m^2/day; mismatch counts and maximum absolute
differences are zero. The original one-hour source/taxis label offset is
explicitly recorded. The final targeted source hash audit `62797943` is now
eligible; no canonical pickle has been promoted yet.

Read-only small-authority after-check
`attempt1/validation/small_authorities_after.json`, SHA-256
`39796459bbc33c6801df923bd65b62467654cb72d0eaf76b74b79222bcd7285b`,
matches all 12 retained config, site-validation-summary and terminal C/N
file hashes, sizes and mtimes against pre-amendment values. The original
Phase 06D root summary still hashes to
`006bf17a7c171e47b8f13842eaa0815389ca68513e57b06f550b0a8e7e069c5e`.
Scratch quota before publication showed 5,820,069,076 KiB used of
21,474,836,480 KiB soft block quota and 8,752,879 of 10,000,000 soft
inodes. This small-authority check is separate from the queued targeted
large-source hash audit and does not claim a full native-history rehash.

Final targeted source-protection job `62797943` completed `0:0` in 00:00:13
on shared QOS (six effective CPUs for the four-CPU/8-GiB request; the short
batch had no sampled MaxRSS). Its report
`attempt1/validation/representative_sources_after.json` is **byte-identical**
to `input_metadata/representative_sources_before.json`, both SHA-256
`2cbcd3afa0c87fe549ab36dd5d6badcb1a97e116fba68496363b0544f57946dc`.
It covers 128 targeted EFC and original PPE2 source paths across all sites,
four separated IDs and GPP/SR/TSOI/K_SOIL3. The distinct all-value candidate
validators read every selected source value; this hash audit establishes
targeted source-file immutability, not a full payload hash of all 151,552
accepted products. A final compact readiness check found all four metadata-only
canonical preimages byte-identical to their backups, all candidate SHA-256
values consistent across build/independent/actual-adapter reports, four times
2,323,292,160 exact all-variable comparisons, and four actual adapter checks
with exact full GPP/SR arrays. No amendment job was active before publication.

Controlled four-site publisher `62799913` was submitted from exact
`attempt1/logs/publish_all.sbatch` SHA-256
`baa63cd990eeba1f532c2fe1a00491061892ca1b69fd5a441106441d63e6821c`
after a fresh shared-QOS policy test, quota check and complete compact readiness
review. Executed publisher source `scripts/publish_06da_pickle.py` SHA-256 is
`8bb177daaaec280044c1d8cbad07b2b447cfa925bf07b4acbbb3ce2c7ddd2162`.
The script first checks every site without mutation, then promotes sites
sequentially with unchanged preimage/backup checks, same-filesystem hardlink
staging, atomic replacement, full checksum and reopened schema checks; a
post-replacement failure restores the byte-identical original from its
protected backup. It requests one task/node, four explicit CPUs, 64 GiB and
90 minutes under shared QOS. Slurm initially showed 35 effective pending CPUs
because its memory-to-CPU rule expands the request. The publisher remains
pending on scheduler priority at this entry; no canonical replacement is
claimed until its reports and terminal accounting are reviewed.

Final scheduler-free checks before publication: 28 OLMT reconstruction,
strict-branch and annual-config tests passed; the campaign publication rollback
fixture passed. The first campaign test invocation omitted OLMT `PYTHONPATH`
and failed to import `model_ELM` before running any test; rerunning the
unchanged test with the exact submitted-job class import path passed. Both
worktrees passed `git diff --check`. Approved interpreter/dependencies are
Python 3.11.16, NumPy 1.26.4, netCDF4 1.7.4, h5py 3.16.0 and xarray 2026.7.0.

While publisher `62799913` was still pending, the owner-requested resource
efficiency review was applied to its effective allocation. Earlier original
pickle readback peaked at 33,526,344 KiB (about 32 GiB), and this publisher
opens one candidate per separate Python process. The sole scheduler update
was `scontrol update JobId=62799913 MinMemoryNode=49152`, reducing the pending
memory request from 64 to 48 GiB while retaining roughly 16 GiB measured
RSS margin. `scontrol show job` confirmed `ReqTRES=cpu=4,mem=48G,node=1`,
`MinCPUsNode=26`, unchanged one-task script and 90-minute limit, and no
dependency. The retained submitted script still shows its original 64-GiB
request; this post-submission adjustment is part of exact execution
provenance. Publication acceptance remains dependent on terminal status and
all four site reports.

Publisher `62799913` completed `0:0` in 00:05:03 on shared QOS with 26
allocated CPUs after the 48-GiB pending-job update; batch MaxRSS was
22,145,556 KiB and TotalCPU 04:40.477. All four read-only preflights completed
before the first canonical mutation. It then promoted ABBY, JERC, OSBS and
SOAP sequentially, reopening and hashing each canonical pickle in its real
`pklfiles/` path. Per-site publication report SHA-256 values are ABBY
`38fd93b6d52cac592ba52da1dc0f3dce1ee232e7c491065a1aa7b9ed4a43ce45`,
JERC `0f32808bf7e4817f3bb70ec9e8ce3b515f6d534ac7eb790ee2c767b5c0ec6989`,
OSBS `3658cd562b2c01f101e9e23278b0185ba2dafeefd1d4febe38e1c7b7d09c5526`,
SOAP `fc7637c1986b3ef5868755bcf45806b2d1ccd7aa2321947cb18055e356c51dec`.
Canonical checksums equal the independently accepted staged candidates:
ABBY `de160427c3ddb29d48302e5c7d68a3d17895f42eafd2778f89e7808ec0079e0f`,
JERC `ea163eab87e429e6d6c7b1679332f08af0a33339a2981fe05b7b83ac75016f01`,
OSBS `eb390d7e838d840ac0b3f90070f0b1ac9d291e141de93dd71f674948632411ec`,
SOAP `5e628968d8c4c0c061ddb682b8842122118917544fd8d95b917893ef0ca7af3f`.
ABBY/JERC/OSBS each have 18,587,881,800 bytes; SOAP has 18,587,881,833
bytes. A separate compact post-job check confirmed canonical and candidate
inodes match at each site, exact expected size/hash identity across build,
independent and adapter reports, all four backup digests, and 1,024 members,
61,320 hours, 37 variables and 2,323,292,160 exact aggregate comparisons per
site. Publisher stderr was empty. The original metadata-only archives remain
read-only and unchanged; no rollback was required. The final compact amendment
manifest and repository commits remain closeout steps.

Final source-protection report
`attempt1/validation/final_protection_check.json`, SHA-256
`eb539a650fa7c911ebbd7f9ee93cee6fea07006f54e381158dc05d74b103306b`,
reconfirmed all 12 small accepted authorities, original 06D summary, v0.9
plan, original matrix and parameter list, unchanged size/mtime for all four
read-only original PPE2 reference pickles, and SHA-256/read-only mode for all
four immutable metadata-only backups. The targeted 128 source hashes remained
identical before and after. It does not assert a full bulk rehash of all
scientific source files; the independent validators performed full selected
value readback instead. Terminal parent/batch/extern Slurm accounting for the
amendment is `attempt1/logs/resource_allocations_final.txt`, SHA-256
`dacbcb8b259d9faab68cf8550f227001acb7cafaf42e373d8726f7216cdb130c`.
Exact executed functional, configuration, inventory, downstream adapter and
submission-script bytes (43 files) are frozen in
`attempt1/input_metadata/executed_file_fingerprint_final.json`, SHA-256
`e8ec6f61c401ed11a9afe8a6c23b6300e0afe54ad47a9cdfbc77556b7309b6e7`,
with the approved Python 3.11.16 interpreter and dependency versions. A
provisional fingerprint made with the login shell's Python 3.13 was preserved
under `executed_file_fingerprint_builder_env.json` and was superseded before
acceptance; no executed job used that interpreter.

The accepted compact scratch manifest was published last at
`attempt1/amendment_summary.json`, 24,495 bytes, SHA-256
`358c0eb060099e05ad7d65554e7f425069150f23bcaa9a8dfa2a5f299ddc8a3e`.
It binds the immutable 06D root, original matrix/parameter list, four backups,
four canonical pickle hashes and sizes, ordered member/sample-row identities,
all independent and actual Iter019 adapter reports, full source-protection
evidence, exact runtime source/submission hashes and jobs/resources. All
9,293,168,640 aggregate comparisons and 502,333,440 prepared GPP/SR
comparisons passed exactly with zero mismatches. The legacy one-hour source
value/taxis offset remains an explicit interface caveat. No model, accepted
NetCDF, forcing, terminal C/N, original PPE2 product or downstream branch was
modified; no surrogate snapshot, fit or calibration was run.

Final OLMT repository review staged only
`reconstruct_ensemble_pickle.py`,
`tests/test_reconstruct_ensemble_pickle.py`, and
`examples/README_external_final_branch_ensemble.md`; `git diff --cached
--check` passed. The executed utility and test still hashed to their frozen
runtime values `fc8fa555481dd5bf6fd54147779deeecba21363ea391333246b8c80e46b15438`
and `bdf1aa3a6a8feba0b1702dec37604350b107241ceb14bd2b1e8426a9c1fefc19`.
The **single final OLMT local commit** is
`beab8a51fc5288a99b4e19b0a1ad9c8cd929b6c5` on `feature/pmcpu-efc`;
its worktree was clean after commit. The tracked compact campaign index
`log/06da_pickle_reconstruction_summary.json` now records this actual OLMT
commit and the accepted scratch manifest. The campaign final commit will be
reported in the handoff, without a follow-up bookkeeping commit. No push.
