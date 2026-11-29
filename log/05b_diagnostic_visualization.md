# Phase 05b — Diagnostic visualization of the ABBY 2019–2024 EFC-ON treatment

**Campaign:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Branch:** `feature/efc-lignin`
**Starting commit:** `4af7c38559c23487a6da6eaf90399a8656f2ff31`
**Date:** 2026-11-28
**Scope:** analysis corrections on existing Phase 05 / 04C / 04D outputs, then a compact diagnostic figure set. No model rerun. Production Fortran, executable, initialization, forcing alignment, and Option A product unchanged.

**Validation after corrections: PASS.** Plotting proceeded from the corrected summary.

Δ = EFC-ON − EFC-OFF throughout. Calendar is noleap.

## 1. Analysis corrections (before plotting)

### 1.1 Annual-mean stocks vs endpoints

h0 uses `cell_methods=time: mean` and files named by the **upper bound**. The previous table labeled those annual averages as 1 January endpoints (including the 1-hour initialization file). Corrected:

- **Annual means** from h0, labeled by the physical year averaged; initialization output excluded.
- **Endpoints** from the last physical hourly h1 record ending at each 1 January, plus restart column-0 `totsomc` / `totlitc` at 2025-01-01 (the only OFF restart retained).
- Unweighted `litr3c_vr` / `cwdc_vr` sums removed from quantitative interpretation.

| Quantity | Previous (mislabeled “2025-01-01 endpoint”) | Corrected |
|---|---|---|
| 2024 annual-mean ΔTOTSOMC | +2.738 g C m⁻² (called an endpoint) | **+2.738 g C m⁻² annual mean of 2024** |
| 2025-01-01 ΔTOTSOMC | — | **+3.505 g C m⁻²** (restart col 0; h1 last hour +3.506) |
| 2024 annual-mean ΔTOTLITC | +8.632 g C m⁻² (called an endpoint) | **+8.632 g C m⁻² annual mean of 2024** |
| 2025-01-01 ΔTOTLITC | — | **+6.040 g C m⁻²** (restart col 0 = h1 last hour) |
| LITR3C peak | “+15.9 at 2021” (2020 annual mean) | **+18.36 g C m⁻² at 2021-01-01 endpoint**; 2020 annual mean +15.89 |

### 1.2 Comparison acceptance

The helper now identifies initialization output from the **configured start time**, requires the complete hourly `(begin, end)` schedule and 1-h duration, matching ON/OFF coverage, all expected 2019 pilot intervals, and all required fields. Duplicates, missing fields, and collected issues fail acceptance. Pilot comparison is exact numerical equality of the compared arrays (8,760 × 17 = 148,920 comparisons, max abs diff 0). Rate reconstruction is unchanged (525,600 layer-hours, max residual 7.4e-15 s⁻¹). Targeted `tests/efc/test_hist_lib.py` regressions pass.

### 1.3 Hydrothermal statistics and the 2022 maxima

Per active layer and year: signed mean, mean |Δ| (MAD), RMSE, 95th/99th |Δ|, and located max |Δ| with sign, time, layer/depth, ON and OFF values. |signed mean| is not MAD. Unweighted means across layers are not vertically integrated soil quantities.

The previously reported 2022 maxima are **independent events**:

| Event | Time (interval begin) | Layer (depth) | Signed Δ | Duration definition |
|---|---|---|---|---|
| max \|ΔTSOI\| | 2022-11-06 22:00–23:00 | 1 (0.71 cm) | **−4.469 K** (ON 273.15, OFF 277.62) | 2 h, \|Δ\| ≥ 10% of peak at that layer (descriptive) |
| max \|ΔH2OSOI\| | 2022-01-07 04:00–05:00 | 4 (11.9 cm) | **+0.065 m³ m⁻³** (ON 0.655, OFF 0.589) | 13 h, same 10% rule |

**Temperature event**
The figure shows ON reaching approximately 273.15 K one hourly sample before OFF. At the largest difference, OFF is about 277.62 K. In the next interval, the temperature difference changes sign as OFF reaches 273.15 K and ON has already risen again. The trajectories then rapidly reconverge.
That supports a brief timing difference in a temperature transition near freezing. It does not resemble a persistent multi-kelvin divergence between the simulations. `figures/05b/fig06a_event_tsoi.png`

**Soil-water event**
The water figure shows ON reaching a high-water plateau before OFF. OFF subsequently catches up, after which the two curves closely overlap. The large instantaneous difference therefore reflects a temporary difference during the wetting transition. `figures/05b/fig06b_event_h2osoi.png`

In both selected event layers, O_SCALAR remains 1 throughout the displayed windows. These particular excursions therefore do not provide evidence of an oxygen-limitation transition.

The revised evidence supports a more precise conclusion about the offline experiment: typical hydrothermal differences are small, with identifiable short-lived excursions. That is substantially better supported than the earlier conclusion based primarily on signed annual means.

They do not coincide in time or layer. Duration is descriptive only and is not an acceptance criterion for the offline approximation.

## 2. Figure index

Directory: `figures/05b/` (PNG + PDF). Tables: `figures/05b/tables/`. Statistics: `log/05b_diagnostic_statistics.json`.

| File | Caption |
|---|---|
| `fig01_efc_vs_tw` | Ten active layers: prescribed daily Option A EFC lignin scalar vs OFF daily-mean T_SCALAR×W_SCALAR (product formed hourly before averaging). ON T×W is dashed and nearly overlays OFF. Values not renormalized. |
| `fig02_klitr3_rate` | K_LITR3 ON/OFF and Δ by layer (s⁻¹), layer-specific scales. The rate includes depth and oxygen; EFC replaces only T×W. |
| `fig02b_klitr12_feedback` | Daily-mean ΔK_LITR1 and ΔK_LITR2. Native T×W formulas retained; differences are state feedback. |
| `fig03_carbon_fluxes` | Annual and cumulative duration-integrated ΔGPP, ΔER, ΔHR, ΔLITR3_HR, ΔNEE (g C m⁻²). ELM NEE: negative = net C uptake. LITR3_HR is a component of HR, not stacked with it. |
| `fig04_stocks` | LITR3C, TOTLITC, TOTSOMC, TOTSOMN: monthly-mean ON/OFF (left) and Δ with annual-mean (circles) vs true endpoints (squares) (right). |
| `fig05_hydro_heatmaps` | Daily-mean ΔTSOI, ΔH2OSOI, ΔT_SCALAR, ΔW_SCALAR, ΔO_SCALAR plus daily-max hourly |Δ| strips for TSOI, H2OSOI, and O_SCALAR. |
| `fig05b_hydro_layer_stats` | Per-layer MAD and 95th-percentile \|Δ\| by year for TSOI and H2OSOI. |
| `fig06a_event_tsoi` | Hourly ON/OFF around the 6 Nov 2022 TSOI maximum (layer 1). |
| `fig06b_event_h2osoi` | Hourly ON/OFF around the 7 Jan 2022 H2OSOI maximum (layer 4). |

## 3. Interpretation

1. **EFC vs native T×W.** Option A is a per-layer min–max scalar on [0, 1] with a different seasonal shape than T×W, including long high-EFC stretches (e.g. layer 2 in 2023–2024) and near-zero intervals. ON and OFF T×W nearly coincide, so the hydrothermal feedback on the native product is small relative to the prescribed substitution.

2. **Lignin rates and respiration.** K_LITR3 follows EFC×depth×oxygen, not T×W. Where EFC is below T×W, lignin rates fall and LITR3_HR is reduced (2019–2020). Later years reverse as the accumulated lignin pool and interannual EFC timing change; cumulative ΔLITR3_HR is only +0.04 g C m⁻². Total HR is not equal to LITR3_HR.

3. **Flux compensation.** 2020–2021 dominate: ΔGPP +16.3 and +23.9 g C m⁻², ΔNEE −8.1 and −13.7 (more uptake). 2023–2024 ΔGPP is slightly negative and 2024 ΔNEE is positive. Cumulative ΔGPP +43.1 exceeds ΔER +18.6, leaving cumulative NEE −24.5 g C m⁻². LITR3_HR changes sign after 2020 and largely cancels.

4. **Stocks (corrected sampling).** Endpoint LITR3C peaks at 2021-01-01 (+18.4), not at a 2021 “h0 endpoint.” By 2025-01-01 LITR3C +1.95, TOTLITC +6.04, TOTSOMC +3.51, TOTSOMN +0.33. Annual means of 2024 remain higher for TOTLITC (+8.63) than the 2025-01-01 state (+6.04) because the mean is not the end-of-year stock.

5. **Typical hydrothermal change vs transients.** Typical TSOI MAD is 0.001–0.022 K (largest in 2021) and relaxes thereafter. The 4.47 K surface spike is a two-hour freeze-timing offset (ON reaches 273.15 K one hour before OFF) on 6 Nov 2022; neighboring hours reconverge. The 0.065 m³ m⁻³ wet-up is a 13-hour January pulse at 11.9 cm in which ON reaches a high water content earlier than OFF, then both sit at the same plateau. O_SCALAR crossings remain rare (0.23% of layer-hours) and sub-daily.

6. **What this supports, and what it does not.** At ABBY over 2019–2024, the one-way EFC prescription is applied correctly, first-year output matches the pilot exactly, and typical soil T/θ feedback is small compared with the imposed lignin-rate change. Isolated hourly transients exist and must not be described as the typical difference. The GPP-led NEE response, the pathway from lignin to SOM, and any snow/ice/oxygen mechanism behind the two 2022 events are **not** identified here. Offline EFC cannot respond to the altered state. No C/N/P budget reconstruction was performed. Other sites, calibrated kinetics, and coupled EFC prediction remain out of scope.

## 4. Provenance

E3SM `c5c57db…`, OLMT `9b41863…`, exe `0d4fad5a…`, finidat `07c602a8…`, forcing `650f61d1…` unchanged. Python: `/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python`. Scripts: `scripts/efc_hist_lib.py`, `scripts/analyze_efc_historical_05.py`, `scripts/plot_efc_diagnostics_05b.py`.
