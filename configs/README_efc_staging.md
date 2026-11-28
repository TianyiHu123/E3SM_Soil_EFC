# EFC forcing preparation & namelist staging

Reusable, single-site workflow for the EFC lignin intervention. The model reader
(`EfcLigninForcingMod`, campaign SourceMods) is default-OFF and reads a standalone
`efc_lignin.nml` from the run directory.

## 1. Prepare a site forcing product (exporter)

```
<python> scripts/export_efc_lignin_forcing.py \
    --source  <site scalar-comparison NetCDF (lignin_mean_minmax)> \
    --dest    efc-prediction/<SITE>_<case>_efc_lignin_optA.nc \
    --site    <SITE> \
    --normalization-period <e.g. 2019-2024>     # required if not in source header
```

- Dates, record count, and active-layer count are derived from the source.
- `--site` / `--control-case` are taken from source metadata if present, else
  supplied explicitly. The source **control case** (that produced the hydrothermal
  states) is distinct from the target EFC **treatment case**; names need not match.
- The normalization **reference period** must be explicit (recorded in the source
  header, or passed with `--normalization-period`). It is NOT inferred from any
  prediction/export window. The accepted ABBY source has no period in its header,
  so pass `--normalization-period 2019-2024`.
- Values are copied exactly (no renormalization / interpolation / clipping).

Validate (optionally with the known-complete-product extrema assertion):

The validator re-invokes the exporter for its repeatability (canonical-form)
check, so it MUST forward the same preparation inputs that were supplied to the
original export (via repeatable `--export-arg`). For the accepted ABBY product
(whose header lacks site/normalization-period), the full command is:

```
<python> scripts/validate_efc_lignin_forcing.py \
    --source <source scalar-comparison NetCDF> \
    --output <exported forcing NetCDF> \
    --python <python> \
    --expect-each-layer-01 \
    --export-arg=--site --export-arg=ABBY \
    --export-arg=--normalization-period --export-arg=2019-2024
```
(`--expect-each-layer-01` is the ABBY full-period fixture assertion only; omit it for other sites.)

For another source product that also needs an explicit source control case,
forward it too:

```
    --export-arg=--control-case --export-arg=<SOURCE_CONTROL_CASE>
```

Validation modes:
- default: general validity (A–D) + metadata/provenance (E) + canonical form (G)
  + exporter repeatability (F). Use for the exporter's own canonical output.
- `--general-only`: general time-encoding validity (A–D) only — accepts
  semantically-equivalent encodings (different midnight origin / nonzero or
  negative whole-day first offset representing the same daily instants) and
  skips the canonical-offset (G) and repeatability (F) assertions.

Distinct windows (do not conflate): the **normalization reference period**
(provenance of the scalar values; ABBY = 2019–2024), the **forcing-file
coverage** (dates in the product), and the **model execution period** (the run
segment, which the reader checks for containment at initialization).

## 2. Configure and stage the namelist

Config files (in `configs/`):

| File | Use |
|---|---|
| `efc_lignin.OFF.nml` | EFC disabled (default / EFC-OFF regression). |
| `efc_lignin.ABBY.ON.nml` | ABBY example, accepted product (real path). |
| `efc_lignin.TEMPLATE.ON.nml` | Generic ON template; **no active site default** — set the path. |

The reader looks for `./efc_lignin.nml` in the run working directory. Stage the
chosen file into the transient case RUNDIR:

```
cp configs/efc_lignin.ABBY.ON.nml   <RUNDIR>/efc_lignin.nml     # ABBY ON
# or, for another site:
cp configs/efc_lignin.TEMPLATE.ON.nml <RUNDIR>/efc_lignin.nml   # then edit the path
# or, EFC-OFF:
cp configs/efc_lignin.OFF.nml       <RUNDIR>/efc_lignin.nml     # (or omit the file)
```

Ensure `efc_lignin_file` resolves on the compute node. A missing `efc_lignin.nml`
means OFF (no NetCDF access).

## 3. Coverage

At initialization the reader requires the forcing to **contain** the current
execution segment (from the initialized ELM clock); extra records before/after
are allowed, and a continuation run need only cover its own segment. The final
required day is the beginning of the final physical interval (derived from the
actual stop timestamp and timestep). There is no manual model-start/end namelist.

## 4. Test runner

The standalone test harness honors `EFC_PY` (or the active environment) for the
Python interpreter and `EFC_ESMF_MK` for the pinned ESMF `esmf.mk`:

```
EFC_PY=<python> bash tests/efc/run_efc_tests.sh
```
