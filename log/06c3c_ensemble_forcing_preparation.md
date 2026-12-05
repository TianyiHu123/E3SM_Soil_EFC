# 06C3-C: four-site ELM-ready ensemble forcing

## Authority and source gate

Campaign plan v0.9 clarification is local commit
`27482eda95e9af197923aa6490b4e8140e2f3875`; the accepted scientific
50+7 four-site experiment is unchanged. The plan amendment was committed alone
before implementation. The source ELM reader and both accepted SourceMods
profiles, OLMT, pinned E3SM source, native data and upstream predictor remain
unchanged. This phase performs no inference, normalization or ELM simulation.

The read-only preflight verified the accepted upstream main revision
`832920312e1fb3ef3f76f123ac1c4eabaeb4084b` and committed normalization
summary SHA-256
`943576ada874fa5b3434fa0ac6412ce803f18e8e6a1bc25bad86f7a126f85030`
against its Git blob. It also verified the accepted raw summary SHA
`c4c6a12e25e8f1bed435489ea06ae27ea6b12ad28477202627bb285b3f70fdad`,
06C3-A handoff SHA
`6bc84263e539284af605f363ab1b184bae80acbbff5346113c1f296c5bb84c8f`,
and 06C2 completion SHA
`b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77`.
The six executed normalization implementation file hashes matched the accepted
`8329203` blobs; seven raw producer file hashes matched accepted `e05aca3`
blobs. Runtime normalization recorded HEAD `5f55cf6`; its executed file hashes
are the authority for the later `8329203` implementation commit. The old raw
producer records were not rewritten.

For all four sites the preflight matched accepted normalized index, reference,
normalization summary, raw index/site summary, config, 06C3-A CSV/contract and
06C2 source inventory identities. It joined all 1,024 ordered original IDs and
sample rows by site/member, verified static input digests and source case names,
and cross-checked the configured historical start and duration with 06C2
stage/DATM alignment, 06C3-A physical windows, shared-reference slices and
predictor year map. All four accepted instances resolve to the complete
2018-01-01–2025-01-01 exclusive historical window (2,555 noleap days),
with spinup slice `[0:1825]`, historical slice `[1825:4380]`, and no extra
historical warmup. The generic helper derives these values per site; synthetic
2019–2022 and 2016–2024 site contracts passed. Missing or conflicting source
identities fail closed. It does not rehash native history payloads or redo RF
arithmetic; those remain covered by accepted 06C2/06C3-B validation.

The approved spinup stage repeats the *values* of the five-year sequence ten
times on 0201-01-01–0250-12-31, 18,250 days. Historical dates are the site's
accepted decoded prediction dates; for these four sites they span
2018-01-01–2024-12-31, 2,555 days. Synthetic 2013–2017 predictor labels map
to native model 0206–0210 and DATM 2018–2022; they are not observed weather
dates. Native 0205 is antecedent only. The first historical prediction includes
0210 antecedent history. Ten wraps and the stage transition are exact scalar
jumps with no smoothing; these are not realized respiration percentages.
One frozen joint site/layer reference and its 2013-01-01/2024-12-31
normalization period are carried into both files unchanged. The source,
reference, predictor-label and ELM execution calendars are distinct.

## Implementation and focused checks

`scripts/prepare_06c3c_ensemble_forcing.py` verifies accepted source evidence,
reads each combined normalized file and completion, checks its SHA, schema,
full decoded noleap dates and metadata, and uses the generic
`write_output()` writer through an explicit ensemble metadata interface. The
single-case exporter CLI and validator semantics remain intact. The helper
writes private temporary files, reopens them for exact scalar and calendar
checks, then atomically publishes without overwriting existing files. A
separate site validation pass reopens every forcing file and accepted source,
checks exact `np.array_equal` stage values, all repeat boundaries, depth,
reference bounds/provenance, canonical integer dates, masked/nonfinite/range
errors, and expected member paths. Site manifests publish only after complete
acceptance; the four-site root summary publishes last. A same-input recovery
accepts an existing member file only after full source, metadata, calendar and
value revalidation. Changed inputs or implementation require a fresh attempt.

The new scheduler-free test module passes **9/9** tests. It exercises the
current 2018–2024 instance plus shorter 2019–2022 and longer 2016–2024
historical contracts, wrong durations/slices/endpoints/year maps, all ten
exact cycles and stage sentinels, a reopened alternate-window export,
constant-stage values, invalid length, and synthetic normalized product
hash, calendar, depth, identity, reference, phase, mask and nonfinite
rejections. The established `tests/efc/efc_site_prep_test.py` passed all
single-case ABBY/JERC exporter and validator checks, including exact accepted
ABBY values/time. Frozen ABBY forcing SHA-256 remains
`650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18`.
`bash -n` passed for the launchers and `git diff --check` passed. No Fortran
source was edited. Runtime reader/ELM rate acceptance remains 06C4 work.

The tested Perlmutter scratch user quota had about 3.648 TB used of 20 TB,
7,495,819 files used of 10,000,000, and the filesystem reported 14 PB free.
The output tree is ignored by the repository's default-deny `.gitignore`;
tracked frozen ABBY forcing was not touched.

## Bounded pilot

An initial five-member test attempt completed, then the helper gained an
explicit output-alias guard and richer per-layer audit fields. The final
five-member pilot used isolated
`efc-prediction/ensemble/06c3c_joint_v1/test/attempt3`, with original ABBY
`g00001` and boundary-extreme `g00421`, JERC `g00459`, OSBS `g00866`, SOAP
`g00101`, and each site's *full accepted* joint reference. Shared-QOS job
`62683282` completed `0:0` in **32 seconds**. The effective pilot time limit
was reduced while pending from 30 to 5 minutes for backfill; no source or
script inputs changed. Its eight exact export/validation steps measured peak
process RSS up to **58,224 KB**, and the attempt uses about **2.0 MB** on disk.
All ten pilot files were reopened and validated with zero scalar discrepancy,
including all cycle and transition boundaries. Pilot maxima of absolute cycle
wrap were ABBY 0.6998143796973897, JERC 0.5734460740763009,
OSBS 0.7794205764862734 and SOAP 0.8667921693142598. The first ABBY pilot
attempt `62683156` also completed `0:0`; a queued superseded pilot job
`62683210` was cancelled before starting when manifest fields were improved.
Only `attempt3` supports the final production gate. No pilot file is a
production authority.

## Four-site production

The isolated operational population is
`efc-prediction/ensemble/06c3c_joint_v1/operational/attempt1`. Its
`attempt_identity.json` records the executed helper/exporter
SHA-256s `2e96ea9536986da80593db5d2667520d0a0951821642b626a63256da01cadafd`
and `3cb1911fbe5cf41ac85daccb0b0e5d8146a9b238e06ee5f37f9f0f8b65b169da`.
The actual submission-time campaign HEAD was
`27482eda95e9af197923aa6490b4e8140e2f3875`; this is distinct from the
later implementation commit. The attempt identity locks executed file bytes.

Four independent shared-QOS, account `m4803`, CPU-only site jobs were
submitted with 2 requested CPUs, 8 GB and a 6-hour script limit.
While pending, their effective Slurm time limits were reduced to 4 hours from
the measured pilot throughput; the submitted scripts were retained byte-for-byte. Each script uses
`set -euo pipefail` and runs export then independent site validation; it
cannot publish a site manifest after a failed predecessor. Exact scripts,
stdout/stderr and `/usr/bin/time -v` measurements live under each site's
`logs/` folder. Submission record SHA-256:
`6cf505c55662516e5230cbda5bed24760286bcf58ac6d9e624a77dfbf6a09e65`.

| Site | Job | Status | Members accepted | Files accepted |
|---|---:|---|---:|---:|
| ABBY | 62683381 | `COMPLETED 0:0`, 3:41 | 1024 | 2048 |
| JERC | 62683382 | `COMPLETED 0:0`, 3:47 | 1024 | 2048 |
| OSBS | 62683383 | `COMPLETED 0:0`, 3:14 | 1024 | 2048 |
| SOAP | 62683384 | `COMPLETED 0:0`, 3:45 | 1024 | 2048 |

The complete four-site root summary at
`efc-prediction/ensemble/06c3c_joint_v1/operational/attempt1/forcing_summary.json`
was published **last**, after all site jobs and independent validations passed.
Its SHA-256 is
`a5216ec303eb1011605edb9e9314cb8c00f1f089cbb07a130c8e65fb114cdb4a`.
The compact committed-index candidate is `log/06c3c_forcing_summary.json`,
SHA-256 `0aaa99394e263c2111542a7e321cad0e1ae3c8caf8280a43f2e08180477df7e1`.
The root confirms 4,096 original members, 8,192 stage files, 852,172,800
scalar layer-days (6,817,382,400 float64 data bytes before NetCDF overhead),
zero validation failures and zero scalar discrepancy. Actual NetCDF storage is
**7,354,597,376 bytes** (1,838,649,344 bytes/site). Each site produced
18,250 spinup and 2,555 historical days/member; the latter is the derived
accepted site schedule, not a generic seven-year requirement. Exact stage
CSV/index/reference/validation paths and digests appear in the compact JSON.

The site validator reopened all 8,192 NetCDFs and their accepted combined
normalized sources, checking byte-hashed source identity, complete decoded
noleap axes, canonical integer offsets, ten ordered layers and source depths,
finite `[0,1]` float64 values, and exact elementwise phase/repetition mapping.
It checked all nine internal five-year wraps and the spinup-to-historical
transition without smoothing. The full member indexes record per-layer
extrema, source windows, joint bounds, original row, stage dates, path and
checksum for each output. Post-production preflight rechecked the accepted
upstream/reference/index, native handoff and static source hashes; the
upstream worktree and tracked frozen ABBY forcing remained unchanged.

Observed maximum absolute cycle-wrap jumps were ABBY 0.6998143796973897,
JERC 0.5734460740763009, OSBS 0.7794205764862734, SOAP
0.8667921693142598. Maximum historical transitions were ABBY
0.6998143796973897, JERC 0.47101526026042356, OSBS 0.3381728640351639,
SOAP 0.6997386217663613. These are normalized scalar discontinuities, not
realized respiration percentages. They are retained for 06C4 pilot selection.
`/usr/bin/time -v` measured per-process peak RSS at 59–68 MB, while Slurm
batch MaxRSS reported 6.1–8.4 GB (JERC near its 8 GB allocation); both
measurements are preserved rather than treated as interchangeable. The jobs
requested 2 CPUs each; Slurm allocated 6 CPUs and 8 GB on one node/site.
No rerun or repair was needed.

The full 50-year forcing is intentional; the reader does not cycle it. The
next 06C4 phase will select explicit immutable member/stage paths and test
ABBY `g00421` among its small pilot, branch from the original 0201 checkpoint,
and use the new EFC-adjusted 0251 state for historical startup. None of that
model work is performed here.
