# Phase 02 — ELM-Compatible EFC-Lignin Forcing Preparation

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Phase:** 02 (data conversion and validation only — no ELM/Fortran edits, no CIME cases, no builds, no Slurm)
**Date:** 2026-11-24
**Status:** Complete; all acceptance criteria passed; ready for owner review
**Governance:** `Implementation_Plan.md` and `log/01_preflight.md` were read but not modified.

---

## 1. Executive summary

**Objective.** Convert the existing EFC-lignin scalar-comparison NetCDF into a new, ELM-compatible forcing file that exposes `efc_lignin_scalar(time, levdcmp)` on ELM's 365-day `noleap` calendar, preserving the Option A `lignin_mean_minmax` values exactly and correcting only the time coordinate.

**Actions completed.**

1. Wrote a standalone converter `scripts/export_efc_lignin_forcing.py` (v1.0.0).
2. Wrote an independent validator `scripts/validate_efc_lignin_forcing.py`.
3. Produced `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc` (2190 × 10, `noleap`, offsets 0..2189).
4. Ran all six validation tests (A–F) from an independent reopen of both files.

**Overall status: PASS.** Independent validation returned `OVERALL: PASS` (exit 0). Elementwise equivalence to the source is exact (max absolute difference 0.0 over 21,900 values, 0 mismatches, 0 non-finite). The original source file is unchanged (SHA256 verified before and after). No temporary files were left behind.

---

## 2. Source data provenance

| Property | Value |
|---|---|
| Source path | `/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ctrlvertsoc/operational/attempt3/scalar_comparison/ABBY_ctrlvertsoc_lignin_vs_scalars.nc` |
| Source SHA256 | `c2a426ce0218ff0efd9a361796dca84d7b54f979e25e7d5da1ac496f0681cc02` |
| Source variable used | `lignin_mean_minmax(time, soil_layer)`, float64 |
| Dimensions | `time = 2190`, `soil_layer = 10` |
| Depth coordinate | `soil_node_depth_cm(soil_layer)`, float64, cm |
| Layer index | `soil_layer = 1..10` |
| Source time units | `days since 2019-01-01 00:00:00` |
| Source calendar | `proleptic_gregorian` (Feb 29 already excluded; two `+2` offset gaps) |
| First / last date | 2019-01-01 / 2024-12-31 |
| Normalization | Option A, per-layer min–max to [0, 1] |
| Missing values | None (0 NaN/Inf) |
| Per-layer range | min = 0, max = 1 for every layer |

Other variables in the source (`lignin_mean`, `lignin_q025`, `lignin_q975`, `t_scalar`, `w_scalar`, `tw_product`) are **not** needed in the ELM forcing and were not copied. The source file was read only and left unchanged (SHA256 re-verified after export).

The source SHA256 matches the value recorded in Phase 01, confirming the same input artifact.

---

## 3. Implementation

### Newly created files

| File | Purpose |
|---|---|
| `scripts/export_efc_lignin_forcing.py` (v1.0.0) | Standalone converter (CLI). Depends only on `numpy`, `netCDF4`, `cftime` for portability. |
| `scripts/validate_efc_lignin_forcing.py` | Independent validator (tests A–F). Uses `numpy`, `netCDF4`, `cftime`, and `xarray` (Test E CF-decode). |
| `efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc` | The ELM-compatible forcing product. |

No other project files were created or modified. `scripts/` and the output live entirely under the campaign root. The external repository `/pscratch/sd/t/tianyihu/efc-model-refactor` was not touched.

### Conversion procedure

The converter (`export_efc_lignin_forcing.py`) takes `--source` and `--dest` paths and:

1. Computes the source SHA256 and opens the source read-only.
2. **Validates** the source before writing anything: `lignin_mean_minmax` present and 2-D; layer dimension exactly 10; values finite; values within [0, 1]; no degenerate (min==max) layer; depth variable present/finite; `time` strictly increasing; no Feb 29 present; first date 2019-01-01 and last date 2024-12-31. Any failure raises a non-zero exit and writes nothing (fail-loud, no silent repair, no clipping).
3. **Copies** `lignin_mean_minmax` into `efc_lignin_scalar` as float64 with no arithmetic transformation, preserving time-record and layer ordering.
4. **Rebuilds** the time coordinate as contiguous integer offsets `0..N-1` with `units="days since 2019-01-01 00:00:00"` and `calendar="noleap"`. It then reconstructs the (year, month, day) tuples from those no-leap offsets and asserts they equal the source (year, month, day) tuples for all 2190 records — guaranteeing a correct 1:1 remap (the source already omits Feb 29, so no record is dropped or duplicated). It also asserts 365 records per calendar year.
5. Writes `levdcmp = 1..10`, copies `soil_node_depth_cm` unchanged, and attaches provenance + scientific caveat global attributes.
6. Refuses to overwrite an existing destination unless `--overwrite` is given (and always refuses if destination == source).
7. Prints a concise summary (paths, both checksums, record counts, date span, offsets, value range).

### Commands run

```bash
PY=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
SRC=/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ctrlvertsoc/operational/attempt3/scalar_comparison/ABBY_ctrlvertsoc_lignin_vs_scalars.nc
DEST=/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc

$PY scripts/export_efc_lignin_forcing.py --source "$SRC" --dest "$DEST"
$PY scripts/validate_efc_lignin_forcing.py --source "$SRC" --output "$DEST"
ncdump -h "$DEST"
```

Converter summary output (verbatim):

```
EFC-lignin forcing export complete
  source      : .../ABBY_ctrlvertsoc_lignin_vs_scalars.nc
  source sha256: c2a426ce0218ff0efd9a361796dca84d7b54f979e25e7d5da1ac496f0681cc02
  dest        : .../ABBY_ctrlvertsoc_efc_lignin_optA.nc
  dest sha256 : 650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18
  records     : 2190 (time) x 10 (levdcmp)
  first date  : 2019-01-01
  last date   : 2024-12-31
  time offsets: 0..2189 (calendar=noleap)
  value range : [0.000000, 1.000000]
  normalization: Option A, per-layer min-max
```

A second run without `--overwrite` exited 1 and preserved the existing file (write-protection verified).

---

## 4. Output NetCDF specification

**Path:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/efc-prediction/ABBY_ctrlvertsoc_efc_lignin_optA.nc`
**Size:** 199,783 bytes **SHA256:** `650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18`

`ncdump -h` (verbatim):

```
netcdf ABBY_ctrlvertsoc_efc_lignin_optA {
dimensions:
	time = 2190 ;
	levdcmp = 10 ;
variables:
	double efc_lignin_scalar(time, levdcmp) ;
		efc_lignin_scalar:long_name = "EFC-lignin relative-abundance decomposition multiplier (Option A, per-layer min-max normalized ensemble mean)" ;
		efc_lignin_scalar:units = "1" ;
		efc_lignin_scalar:normalization = "Option A, per-layer min-max" ;
		efc_lignin_scalar:source_variable = "lignin_mean_minmax" ;
		efc_lignin_scalar:comment = "Prescribed daily multiplier intended to replace t_scalar*w_scalar for the lignin litter pool (i_litr3) only; depth and oxygen modifiers are retained in ELM. Values copied exactly from source." ;
	int time(time) ;
		time:units = "days since 2019-01-01 00:00:00" ;
		time:calendar = "noleap" ;
		time:long_name = "time" ;
		time:axis = "T" ;
	int levdcmp(levdcmp) ;
		levdcmp:long_name = "ELM biogeochemically active decomposition layer index (1-based)" ;
		levdcmp:comment = "nlevdecomp = 10 active layers for ABBY_ctrlvertsoc (use_vertsoilc=.true., nlevsoi=10). Layers 11-15 (nlevdecomp_full=15) do not participate in decomposition and are intentionally absent." ;
	double soil_node_depth_cm(levdcmp) ;
		soil_node_depth_cm:units = "cm" ;
		soil_node_depth_cm:long_name = "soil node depth of each active decomposition layer" ;

// global attributes:
		:title = "ELM-compatible EFC-lignin forcing (Option A), ABBY_ctrlvertsoc" ;
		:site = "ABBY" ;
		:control_case = "ABBY_ctrlvertsoc" ;
		:source_file = ".../ABBY_ctrlvertsoc_lignin_vs_scalars.nc" ;
		:source_sha256 = "c2a426ce0218ff0efd9a361796dca84d7b54f979e25e7d5da1ac496f0681cc02" ;
		:source_variable = "lignin_mean_minmax" ;
		:source_time_units = "days since 2019-01-01 00:00:00" ;
		:source_time_calendar = "proleptic_gregorian" ;
		:efc_normalization = "Option A, per-layer min-max" ;
		:prediction_period = "2019-2024" ;
		:calendar = "noleap" ;
		:n_active_decomp_layers = 10 ;
		:nlevdecomp = 10 ;
		:nlevdecomp_full = 15 ;
		:export_script = "export_efc_lignin_forcing.py" ;
		:export_script_version = "1.0.0" ;
		:created = "2026-11-24T11:23:17Z" ;
		:scientific_caveat = "Option A uses per-layer minimum and maximum EFC abundances from the complete 2019-2024 historical period. It is intended for a retrospective structural sensitivity test and is NOT a physically calibrated decomposition-rate multiplier. ..." ;
		:conventions_note = "time regenerated as contiguous no-leap day offsets 0..N-1; source already excluded Feb 29 so records map 1:1." ;
}
```

Notes on type choices: `efc_lignin_scalar` and `soil_node_depth_cm` are `float64` (`f8`) matching the source; `time` and `levdcmp` are 32-bit integers (`int`). Integer `time` with a CF `units`/`calendar` pair decodes cleanly under both `netCDF4` and `xarray`/`cftime` (verified in Test E).

---

## 5. Validation results

Independent validator output: `OVERALL: PASS` (exit 0). Each test re-opened the source and/or output from scratch.

| Test | Check | Expected | Actual | Status |
|---|---|---|---|---|
| **A** | Dimensions & layer correspondence | `time=2190`, `levdcmp=10`, dims `(time,levdcmp)`, `levdcmp=1..10`, depths == source, no extra dims | time=2190, levdcmp=10, dims=(time,levdcmp), levdcmp_match=True, depth_match=True, extra_dims=[] | **PASS** |
| **B** | Calendar conversion | noleap; units correct; offsets 0..2189 step 1; first 2019-01-01; last 2024-12-31; 365/yr; all 2190 date tuples match source; leap boundaries adjacent; ordinary boundary adjacent | calendar=noleap, units_ok=True, offsets_ok=True, step1=True, first=(2019,1,1), last=(2024,12,31), 365_per_year=True, date_tuples_match=True, leap2020_adj=True, leap2024_adj=True, ordinary_adj=True | **PASS** |
| **C** | Numerical equivalence (elementwise) | shapes (2190,10); max_abs_diff=0; mismatches=0; non-finite=0 | shape_ok=True, total=21900, max_abs_diff=0.0, mismatches=0, non_finite=0 | **PASS** |
| **D** | Normalization integrity | all finite; all in [0,1]; each layer min==0 and max==1 | finite=True, in_[0,1]=True, each_layer_min0=True, each_layer_max1=True | **PASS** |
| **E** | Metadata & compatibility | netCDF4 + xarray reopen; CF decode first/last correct; units='1'; calendar=noleap; provenance present; recorded `source_sha256` == actual | netCDF4_ok=True, xarray_ok=True, cf_decode_ok=True, units=1, time_cal=noleap, provenance=True, sha_match=True, xr_first=(2019,1,1), xr_last=(2024,12,31) | **PASS** |
| **F** | Repeatability | second export → identical scalar values, time, depths, levdcmp, stable metadata | values=True, time=True, depths=True, levdcmp=True, metadata=True | **PASS** |

### Explicit numerical equivalence (Test C)

- Total compared values: **21,900** (2190 × 10)
- Maximum absolute difference: **0.0**
- Mismatched elements: **0**
- Missing / non-finite elements: **0**
- Per-layer minimum: `[0, 0, 0, 0, 0, 0, 0, 0, 0, 0]`
- Per-layer maximum: `[1, 1, 1, 1, 1, 1, 1, 1, 1, 1]`
- Per-layer mean: `[0.476524, 0.300353, 0.221108, 0.571194, 0.582288, 0.579845, 0.478882, 0.585002, 0.202199, 0.224617]`

### Calendar-boundary results (Test B)

- 2020-02-28 → 2020-03-01 are **adjacent** in the output no-leap calendar (no Feb 29).
- 2024-02-28 → 2024-03-01 are **adjacent** in the output no-leap calendar (no Feb 29).
- 2019-12-31 → 2020-01-01 are adjacent (ordinary year boundary).
- All 2190 (year, month, day) tuples, decoded independently from the source Gregorian axis and the output no-leap axis, are identical.

Statistical agreement was **not** accepted as a substitute for elementwise equality; Test C performs a strict `out != src` element count.

---

## 6. Reproducibility

- **Python interpreter:** `/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python`
- **Versions:** python 3.11.16, numpy 1.26.4, netCDF4 1.7.4, cftime 1.6.5, xarray 2026.7.0
- **Converter:** `scripts/export_efc_lignin_forcing.py` v1.0.0 (self-identifying via `export_script_version` global attribute)
- **Commands:** see §3.
- **Source SHA256:** `c2a426ce0218ff0efd9a361796dca84d7b54f979e25e7d5da1ac496f0681cc02` (unchanged before and after export)
- **Output SHA256:** `650f61d19dea40fc7ce04c0237f646ad7dd04f3ee4cc68eed820226ec098ac18`

Repeatability note: Test F confirms a re-export produces identical scientific arrays, time/levdcmp/depth coordinates, and stable metadata (excluding the `created` timestamp). As the kickoff allows, raw binary file hashes need not match across runs because the `created` timestamp and HDF5 serialization metadata differ; the scientific content is bit-for-bit identical. (In this session the two runs happened to share the same `created` second, but the test does not depend on that.) The converter depends only on `numpy`/`netCDF4`/`cftime`, so it also runs in the NERSC base `nersc-python` environment; `xarray` is required only for the validator's Test E.

---

## 7. Scientific limitations

Option A is a **retrospective, per-layer min–max-normalized relative-abundance multiplier**, not a calibrated kinetic formulation. It scales each layer's EFC-lignin ensemble mean to [0, 1] using that layer's minimum and maximum over the **complete 2019–2024 period**, which:

- sets each layer's observed minimum to exactly 0 and maximum to exactly 1;
- removes absolute across-layer abundance differences;
- uses full-period hindsight (not a prospective online prediction);
- differs structurally from the legacy `t_scalar × w_scalar` product, which is not bounded by 1 and is not forced to 0 (its observed range in the source was `[0, 0.752]`).

The resulting ELM experiment is a **structural sensitivity test**, not a validated replacement parameterization. This caveat is embedded in the output file (`scientific_caveat` global attribute) and must be carried into Phases 05–06.

---

## 8. ELM layer-count clarification

Per the Phase 02 correction (independently verified against `components/elm/src/main/elm_varpar.F90` at commit `c5c57db25b68d8bc87e28f1ff60e6e849939af67`):

```fortran
if (use_vertsoilc) then
   nlevdecomp      = nlevsoi      ! = 10 for ABBY
   nlevdecomp_full = nlevgrnd     ! = 15 for ABBY
else
   nlevdecomp      = 1
   nlevdecomp_full = 1
endif
```

For `ABBY_ctrlvertsoc` (`use_vertsoilc=.true.`, `nlevsoi=10`, `nlevgrnd=15`):

- **`nlevdecomp = 10`** — the number of biogeochemically active decomposition layers.
- **`nlevdecomp_full = 15`** — the full allocation depth used for array sizing and history output.

The decomposition-rate loop in `DecompCascadeCNMod.F90` and the flux loop in `SoilLittDecompMod.F90` iterate over `1:nlevdecomp` (= 10), so **only layers 1–10 participate in active decomposition**. The 15-layer history dimension reflects full-array allocation, not active decomposition.

Consequently the forcing contains **exactly 10 layers** (`levdcmp = 1..10`). No values are generated for layers 11–15 and **no deeper-layer fallback policy is introduced**. This matches the source file (which already contains the 10 active layers) and the existing EFC repository's `N_ACTIVE_LAYERS = 10` convention. The output file documents this in the `levdcmp` variable comment and the `nlevdecomp`/`nlevdecomp_full` global attributes.

This supersedes the Phase 01 report's open question (§7 risk #7 / amendment A4) about mapping 10 EFC layers onto a 15-layer decomposition loop: there are only 10 active decomposition layers, so the mapping is one-to-one over the active layers and the 11–15 concern does not arise for the forcing file.

---

## 9. Issues and recommendations

**Issues / corrections encountered.**

- The NERSC base `nersc-python` environment lacks `xarray`; the OLMT project env `OLMT_pm_TianyiPY311` (referenced by the authoritative control cfg) provides the full stack and was used. The converter was deliberately written to need only `numpy`/`netCDF4`/`cftime` so it is not tied to that env; only the validator's CF-decode test needs `xarray`.
- No data problems were found. The source was already clean (finite, in [0,1], Feb 29 excluded), so the converter's fail-loud guards (non-finite, out-of-range, degenerate layer, unexpected Feb 29, wrong endpoints) were exercised as acceptance gates and all passed on the real input.

**Recommendations for Phase 03 (control reproduction) and beyond.**

- The forcing's `time` origin is `days since 2019-01-01`, while the control history uses `days since 2018-01-01` (both `noleap`). The Phase 04 Fortran reader should map by **calendar (year, month, day)** via `get_curr_date`, not by raw day offset, so the differing origins and restart boundaries are handled correctly. The file is indexable by date because each year has exactly 365 records in order.
- The EFC treatment covers 2019–2024; the reproduced control must provide a usable **2019-01-01** restart (Phase 03 objective). The forcing is independent of the control run and is ready now.
- Keep a Git-backed copy of `scripts/` and this output outside scratch for durability, per the plan's cross-cutting controls.

**Proposed plan amendment (for owner review, not applied):** record in `Implementation_Plan.md` that the active decomposition layer count is 10 (`nlevdecomp`), resolving Phase 01 amendment A4 — the layers 11–15 mapping question is moot because those layers are not biogeochemically active. (Documented here per governance; the plan file was not edited.)

---

## 10. Completion status

All Phase 02 acceptance criteria are satisfied:

1. ✅ New ELM-compatible EFC NetCDF exists at the required path.
2. ✅ Values exactly reproduce the source `lignin_mean_minmax` (max abs diff 0.0; 0 mismatches over 21,900 values).
3. ✅ All 2190 dates map correctly to the no-leap calendar (all date tuples match; both leap boundaries verified).
4. ✅ All 10 decomposition layers correspond to the ELM active soil layers (`levdcmp=1..10`, depths match source, no extra layers).
5. ✅ No missing, non-finite, or out-of-range scalar values.
6. ✅ Independent validation passes (tests A–F, `OVERALL: PASS`).
7. ✅ Export is reproducible (Test F; pinned env and versions recorded).
8. ✅ This report provides evidence sufficient for independent review.

**Phase 02 is complete and ready for owner review. No Phase 03 work (control reproduction), ELM/Fortran edits, case creation, builds, or Slurm submissions were performed.**
