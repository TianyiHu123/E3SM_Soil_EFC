# ABBY 06B2 hydrothermal response diagnostics — work log

## 2026-12-09: agreed scope and source audit

Goal: compare OFF, LITR3-only ON, and LITR3+SOIL3 ON responses over their
shared 2019–2024 period. For each of the 10 active decomposition layers,
show binned flux medians and 25th–75th percentiles against model moisture and
temperature and the moisture/temperature features used by EFC lignin. Use
shared bin edges spanning the combined case range, with bin counts chosen
from range and sample density. Use separate full-period and observation-
collocated GPP/SR figures. Collocated observations use the case's own model
state as x; EFC predictors come from the single operational attempt3 stream.
Show absolute 2 m depth-matched soil C and N stocks over time with observed
horizontal dashed lines. Keep scripts under `scripts/`, figures under
`figures/06b2_l3s3/`, and make one commit when the work is complete.

### Source inventory

- Existing three case paths are declared in `scripts/plot_efc_diagnostics_06b2.py`
  as `CASES_3`. Their h1 histories cover 52,560 hourly intervals in 2019–2024.
- All three h1 streams contain whole-column `SR`, `HR`, `GPP`, `NEE`, and
  `LITR3_HR`, plus layer `TSOI` and `H2OSOI`. OFF and L3+S3 also contain
  whole-column `SOIL3_HR`; L3-only does not.
- `HR_vr` (gC m-3 s-1) exists on annual h0 for all three cases, but is absent
  from h1. Pool-specific layer respiration fields are absent from h0 and h1.
  Actual ELM field names are `LITR3_HR` and `SOIL3_HR` for column totals; the
  source dynamically exposes vertical `*_HR_vr` fields as inactive defaults.
- Annual h0 contains `SOIL1C_vr`–`SOIL4C_vr` and corresponding N pools for
  all three cases. Thus 2 m depth-matched annual stock trajectories can be
  computed using the existing partial-layer integration method in
  `NEON_ppe_vertc/spinup_preprocessing/scripts/preprocess_spinup_cn.py`.
  Whole-profile `TOTSOMC/N` must not be compared directly to 2 m observations.
- ABBY release_0002 observed effective depth is 2.0 m; C is
  32303.95305411877 g C m-2 and N is 2317.321904789272 g N m-2.
  `NEON_ppe_vertcopt/diagnostics/ABBY/collocated_flux.nc` provides observed
  hourly and daily GPP/SR, with processing documented in its diagnostics README.
- EFC operational attempt3 `ABBY_ctrlvertsoc_features.csv` has daily rows for
  2019-01-01 through 2024-12-31 and 15 soil layers. The first 10 align with
  the active decomposition layers. Predictor comparisons therefore use daily
  fluxes and daily model state aggregates to avoid repeating daily features
  across hourly flux records.

### Rerun assessment and proposed recipe (not launched)

Layer-specific binned HR, LITR3 HR, and SOIL3 HR responses need hourly or daily
vertical rates, not six annual h0 means. Prepare isolated clones of all three
accepted runs from the same 2019 initial state and unchanged scientific inputs.
Add `HR_vr`, the actual LITR3 and SOIL3 vertical HR history names, and
`SOIL3_HR` (for the L3-only case) to the hourly `hist_fincl2` list. Confirm
the pool-specific names against the executable's history field registry before
submission. Keep `TSOI`, `H2OSOI`, whole-column fluxes, and existing annual
vertical C/N fields. Run the shared 2019–2024 interval and validate dimensions,
coverage, units, integration of layer HR against column HR, and agreement of
common outputs with the accepted runs before using the rerun for figures.
No rerun has been submitted or approved by this audit.

## 2026-12-09: existing-output figure package

Owner chose to postpone reruns and inspect what the accepted output already
shows. `scripts/plot_abby_hydrothermal_06b2.py` was run on the login node with
the OLMT Python 3.11 environment. It reads only selected h1 variables one
annual file at a time, retaining daily aggregates, plus the small annual h0,
observation, and predictor products. It completed with 2,190 complete days
for each available whole-column flux. The L3-only `SOIL3_HR` h1 coverage is 0,
so its daily curve is explicitly omitted rather than fabricated.

The chosen predictor fields are `SM_theta_res_Y_esm`, `SM_tau_Y_esm`, and
`A_Y_T` from the single original-control operational attempt3 feature table.
Daily model state x values are case-specific. The observed GPP and SR daily
series come from the existing `collocated_flux.nc`; each observation is paired
with the relevant case's x state. For the shared EFC x predictor, one observed
curve is shown. Curves use adaptive 5–10 equal-width bins across the pooled
case x range; points and bars show median and 25th–75th percentiles. The
`provenance.json` records each case's bin counts and paired-observation skill.

Products: 85 PNG/PDF figure pairs and one provenance JSON under
`figures/06b2_l3s3/hydrothermal/` (171 files, about 3.4 MB). They comprise
whole-column flux curves for SR, HR, GPP, NEE, LITR3_HR, and (where hourly
available) SOIL3_HR; separate full-period and observation-matched GPP/SR
sets; annual six-point-per-case layer `HR_vr` against model TSOI/H2OSOI; and
annual 0–2 m C/N stocks with absolute and model-range panels.

Quality checks: the script compiled; all three model streams have 2,190
complete days for SR/HR/GPP/NEE/LITR3_HR. The daily SR values match the
existing 06B2 table at the checked start of 2019. The 2019 annual `HR_vr`
layer integral agrees with h0 whole-column HR in all three cases to float
precision. The annual soil1–4 pool C/N reconstruction is checked against
full-profile `TOTSOMC/N` within 5% before partial-layer 2 m integration.
The figure inventory has 85 PNG and 85 PDF files. Representative SR,
GPP, annual layer HR, and C/N figures were visually inspected.

Descriptive result: the three treatments' binned SR curves are very close
relative to the observed SR offset. Over the 1,083 observed SR days within
2019–2024, MAE is 6.264 (OFF), 6.254 (L3), and 6.301 (L3S3) g C m-2 d-1.
Over 329 observed GPP days, MAE is 1.637, 1.617, and 1.655, respectively.
These small differences do not establish a meaningful observational gain.
At the end of 2024, modeled 2 m soil C is 10305.1, 10308.3, and 10303.4
g C m-2, versus 32304.0 observed; modeled N is 1027.7, 1028.1, and 1027.5
g N m-2, versus 2317.3 observed. The model-range close-up panel reveals
small treatment differences otherwise hidden by the observation gap.
The deep-layer model-temperature panels for whole-column `SOIL3_HR` show
different warm-range responses in OFF and L3S3, making them useful for
follow-up despite the missing L3-only hourly series. They do not isolate
which layer contributes the difference.

Interpretation limits: annual layer HR has only six points per case/layer;
its x values are annual means. Pool-specific vertical HR curves remain
unavailable. EFC features were computed from the original control stream and
are shared across cases; they are not each case's prognostic state. Binned
relationships are descriptive and can reflect seasonality and autocorrelation.
No ELM job was launched. Reruns remain postponed.

## Follow-up: observation x reference and paired comparison

The observed GPP/SR curve in each model-state panel now uses the pointwise
mean of the plotted cases' daily H2OSOI or TSOI as its x value before binning.
The three model curves continue to use their own case's state. In the
three-case package the observation x is the mean of OFF, L3, and L3S3; in the
paired package it is the mean of OFF and L3S3. EFC predictor x values are
already shared across cases. Each observation panel therefore has exactly
one red dashed observation curve with median and 25th–75th percentile bars.
The observation x method is stated on each panel and in its provenance JSON.

The predictor labels now read `Rolling annual mean temperature` (`A_Y_T`),
`Rolling annual mean drying intensity` (`SM_theta_res_Y_esm`), and
`Rolling annual mean drying duration` (`SM_tau_Y_esm`). The original feature
column names remain in filenames for traceability. Two self-contained figure
packages are generated under `figures/06b2_l3s3/hydrothermal/`: `three_case/`
and `control_vs_efc_lignin/`. The latter calls L3S3 `EFC_lignin` throughout
its legends and titles. Each package includes its own annual layer HR and
2 m stock figures as well as the flux curves and provenance. The prior
top-level figures are superseded and removed after verifying both packages.
No additional model calculation or rerun is needed for these revisions.

The final render completed on the login node. Each replacement folder has
85 PNG files, 85 PDF files, and one provenance JSON. Representative observed
model-state and EFC predictor panels from both folders were visually checked
after shortening the headings to prevent clipping. The three-case and paired
provenance files each contain one observed bin-count series per GPP/SR panel
and record their respective model-state mean reference. The obsolete 170
top-level figure files and provenance JSON were removed after these checks.
