# 06C3-A: four-site native source handoff

**Status:** accepted native inputs prepared for independent 06C3-B development;
no EFC calculation, model run, or source edit in this phase. Scientific and
architecture authority remains `Implementation_Plan.md` v0.8 at
`1524e9c5fe14b10b709bbee367778d8f1f26c632`. The upstream code reviewed
was `efc-model-refactor` main `9f3cf388905c12d136365d5afb032060e680cd4a`;
it was not edited. OLMT documentation-only commit
`feba145751bc6917b054768e1416345d1c8e081b` added the ordered branch quick start,
resource and recovery guidance, and the explicit A/B/C review deferrals; no
functional OLMT code changed.

## Accepted input identity and audit

The committed accepted 06C2 summary is
[`06c2_completion_summary.json`](06c2_completion_summary.json), SHA-256
`b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77`.
Its four `production_validation.site_acceptance` flags are true, with 1,024
accepted and zero failed original members each. The completed retry final and
historical jobs, their `afterok` links, and the corrected shared-QOS validation
jobs all report `COMPLETED 0:0`. Their case, config, manifest, sample design,
native executable, and site baseline identities were checked against the
record. The source matrix and parameter-list SHAs are
`fc5524902e98b801f5130147779eb38f44695143b1f30e10555e7a8156905b23`
and `77faf93901e6cb0d7a8d8f31ed161161d573ac26f12515b36e61f979ecea87bf`.
SOAP retains its distinct `parampft1/clm_params_c211124_0.nc` baseline.

`scripts/prepare_06c3a_handoff.py` first verifies each accepted JSONL byte
hash, then checks the ordered `g00001`–`g01024` rows by `(site, member_id)`,
original sample row, original PPE2 reference case/date/directory, distinct
production run directories, new terminal restarts and parameter identities,
source windows, all six driver file paths per member, native units, hourly
means, noleap epochs, and 15-level/10-active-layer geometry. It verifies file
availability and checks NetCDF headers and selected physical `time_bounds` for
`g00001`, `g00513`, and `g01024` at each site in both stages. This is an
identity and availability audit; the 06C2 accepted validator remains the
full-population native payload authority. The native float32 end timestamp
may round away from its float64 physical bound at early model years. The
handoff probes check exact float32 rounding and use the float64 bounds for
physical intervals. No timestamp or history payload was altered.

| Site | Accepted 06C2 inventory SHA-256 | Handoff members |
|---|---|---:|
| ABBY | `7ab55f88dc4ed9179254e1200f12293f24c70ea6e70445c698b33ac329af84b7` | 1024 |
| JERC | `f61ab8d5eb4c6af42e99e6c91d1cd977a1d8b4318d081edf2ce58fd210048fe6` | 1024 |
| OSBS | `4a9c6ac49e7ea29962573343fb278f9b9ac9c24785ab6fb6eb86224dfdb2056c` | 1024 |
| SOAP | `e7f21aad8d9be946c574de46e237a1e04492066a756fcf5a8cdbb5a114088a38` | 1024 |

Each accepted inventory is at
`CAMP/06c2_native/<site>/manifest/validated_members.jsonl`. The new ordered
CSV and site contract are at `CAMP/06c3_handoff/<site>/members.csv` and
`site_handoff.json`. Each CSV has `site,member_id,sample_row,spinup_run_dir,historical_run_dir`
with absolute paths. `CAMP/06c3_handoff/handoff_summary.json` and its committed
copy [`06c3a_handoff_summary.json`](06c3a_handoff_summary.json) give all output
paths and SHA-256 digests. Full CSVs stay in scratch. The site contracts record
original config SHA, exact `case_names` prefix and full stage names, product
roles, static paths and hashes, calendar/geometry, source provenance, and
future joint reference ID. Their `current_upstream_loader_compatible=false`
flag is intentional: the reviewed upstream campaign loader currently accepts
one member `run_dir`, so 06C3-B must add the optional two-segment input mode
without changing its historical-only behavior.

The accepted per-site surface files are the config's
`.../CTSM_NEON/<site>/surfdata_1x1_NEON_<site>_hist_2000_c260408.nc`.
The matching NEON CSVs are
`/pscratch/sd/t/tianyihu/CTSM_Hu/neon_surffiles/<site>_surfaceData.csv`.
All eight files exist; the reviewed upstream `elm.config.load_case_config`
and `elm.surface.load_soil_properties` loaded each site's config and static
properties at the recorded depths. Exact static paths and hashes are in the
site contracts. No missing static prerequisite was found.

To reproduce to a **fresh** output sibling of `06c2_native`, in the accepted
OLMT Python environment:

```bash
python scripts/prepare_06c3a_handoff.py \
  --summary log/06c2_completion_summary.json \
  --output-dir /pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/06c3_handoff_NEW
python -m unittest discover -s scripts -p 'test_prepare_06c3a_handoff.py' -v
```

The script rejects an existing destination and writes only its new handoff
folder after all input validation passes. It does not submit work or read all
native history payloads. Source/model job count in this phase: zero.

## 06C3-B input and calendar contract

For each original `(site, member_id)`, use the two accepted driver directories
in the CSV, plus the site's static surface/NEON properties. Read the native
TSOI, H2OSOI, NPP physical intervals from `time_bounds`; the interval ending
at midnight belongs to the previous day. The full spinup product is
`0201-01-01` to `0211-01-01` (87,600 hours), but select only `0205-01-01` to
`0211-01-01` (52,560 hours). The historical source is `2018-01-01` to
`2025-01-01` (61,320 hours). Aggregate each source segment independently to
24-hour means, then concatenate daily arrays **in memory** in simulation
order. Do not materialize duplicate combined hourly histories. The segments
give 4,745 daily inputs; the first 365 days are antecedent history only.

| Source model year | DATM year | Internal predictor year | Input year | Predicted year |
|---|---:|---:|---:|---:|
| 0205 | 2022 | 2012 | 1 | warmup only |
| 0206 | 2018 | 2013 | 2 | 1 |
| 0207 | 2019 | 2014 | 3 | 2 |
| 0208 | 2020 | 2015 | 4 | 3 |
| 0209 | 2021 | 2016 | 5 | 4 |
| 0210 | 2022 | 2017 | 6 | 5 |
| 2018–2024 | 2018–2024 | 2018–2024 | 7–13 | 6–12 |

The synthetic 2012–2017 labels are predictor dates, **not** observed
meteorological years. Apply the accepted lignin RF and feature equations once
to the ordered 13-year daily input. One 365-day warmup yields one raw 12-year
prediction (4,380 days) per member. The first historical prediction uses the
0210 antecedent history, not a copy of the last spinup EFC day. From 2019
onward, compare against independent predictions on the same 06C2 historical
inputs under the same physical-time reader. Retain the historical-only
regression pathway. This phase generated no such predictions.

## Proposed upstream B output and campaign C consumption

For each site, B should produce one raw and one normalized **combined** product
per original member, one immutable shared site reference JSON, and a
member/result index. The normalized `lignin_mean_minmax(time, soil_layer)` is
`(4380, 10)`, with ordered 1–10 active layers, physical depth in cm, noleap
daily axis 2013-01-01 through 2024-12-31, finite values in `[0,1]`, and
explicit phase indices. Record site/member/control-case identity,
`reference_id`, `reference_sha256`, raw-product checksum, original source
stage/model date/DATM year and synthetic-year mapping. The shared reference
bounds cover all `1024 × 4380` prediction values for each site and layer;
record extrema source member, phase and date and the full population identity.
Freeze one joint min–max reference independently per site/layer across both
prediction phases; do not pool sites/layers, normalize phases separately,
clip, smooth, interpolate, pad, retrain, or replace legacy fixtures. Preserve
existing upstream artifacts. B decides compatible implementation details;
none of these proposed products exists from A.

The campaign consumes the combined normalized product directly. Its disjoint,
exhaustive zero-based half-open slices are `[0:1825]` for the five spinup
prediction years and `[1825:4380]` for the seven historical years. Source
years 0206–0210 are **prediction years 1–5**, because 0205 is warmup only.
06C3-C later repeats the first five prediction years ten times and assigns
actual noleap `0201-01-01` to `0250-12-31` dates (18,250 days); it exports the
last seven years at actual `2018-01-01` to `2024-12-31` dates (2,555 days).
The ELM interface remains `efc_lignin_scalar(time, levdcmp)`, with exact-copy
scalar values/reference bounds. No 50-year expansion belongs in upstream B.

Source dates, synthetic prediction labels, normalization population, and ELM
execution dates are distinct. Later 06C4/06D dual-pool EFC cases branch
independently from the original 0201 checkpoint, adjust for fixed 50 years,
and initialize 2018 historical from their own 0251 state, never from this
native 0211 handoff. Fifty years is a fixed adjustment duration, not proof of
equilibrium. 06C3-B/C, 06C4 and 06D remain unstarted here.
