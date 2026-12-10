# PPE2 top-five control/EFC hydrothermal analysis — work log

## Scope and inputs (2026-12-10)

Compared `NEON_ppe2_vertc` with `NEON_ppe2_vertc_efc_l3s3` at ABBY, JERC,
OSBS, and SOAP. Each site/ensemble has 1,024 members. The observation source is
`NEON_ppe2_vertc/observation_products/release_0003` under
`/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project`; its release manifest SHA-256
is `599b3151e07e8904d3dcdeed698be559186011d97d005772b2f7e5f979474f60`.
The analysis period matches the 06B2 reference: daily 2019–2024 on the ELM
no-leap calendar, with annual h0 soil stocks for the same years.

## Member ranking

`scripts/rank_ppe2_hydrothermal.py` scored each site/ensemble independently:

1. Daily GPP RMSE against eligible `GPP_gated` observations.
2. Daily SR RMSE against eligible SR observations.
3. One joint C/N score from the log residual of observed versus preprocessed
   spinup `TOTSOMC_NEONDEPTH` and `TOTSOMN_NEONDEPTH`, using the release's
   observation-only log covariance at CV 0.3. Both stocks use the site's
   observed effective depth. This is the quadratic term of the joint C/N
   Gaussian log likelihood; constants common to members do not affect rank.

Each score receives a 1-based ordinal rank; the three ranks are summed. Ties
are resolved by GPP RMSE, SR RMSE, C/N score, then member ID. The five lowest
rank sums are paired by ordinal position across ensembles. Every ranking had
1,024 eligible members and zero excluded members.

| Site | Control ranks 1–5 | EFC ranks 1–5 |
| --- | --- | --- |
| ABBY | g00637, g00454, g00506, g00187, g00673 | g00637, g00506, g00454, g00287, g00673 |
| JERC | g00641, g00756, g00805, g00375, g00616 | g00805, g00641, g00324, g00756, g00331 |
| OSBS | g00331, g00805, g00641, g00375, g00579 | g00331, g00375, g00641, g00805, g00210 |
| SOAP | g00734, g00334, g00618, g00448, g00609 | g00598, g00334, g00403, g00314, g00524 |

## Hydrothermal figures

`scripts/plot_ppe2_top5_hydrothermal.py` produced one package per site and
rank pair. Each package plots daily SR, HR, GPP, NEE, LITR3_HR, and SOIL3_HR
against model H2OSOI and TSOI and the three rolling annual predictors
`SM_theta_res_Y_esm`, `SM_tau_Y_esm`, and `A_Y_T`. It follows
`scripts/plot_abby_hydrothermal_06b2.py`, using each member's own state to
compute its 365-prior-day predictors with `elm.features.drydown_metrics`.
The feature source SHA-256 was
`5a08363d28ac022b41f8cc4bf653f46aac1422238cd6b933b9d4a5e801030034`.
Whole-column HR is reconstructed from the eight hourly component fields
because aggregate HR is absent in these PPE2 h1 streams. The packages include
full-period and observation-day curves where applicable, shallow and deep
layers, and annual depth-matched soil C/N stocks from soil1–4 h0 pools.
`HR_vr` is excluded. Per-package `provenance.json` records selected members,
input runs, methods, coverage, bin counts, and observation skill.

## Slurm execution and EFC repair

Ranking array `62955157` requested shared QOS, two CPUs and 4 GB per task,
with indices 0–7 and no array cap. Its initial ABBY and JERC EFC tasks (1 and
3) failed because the compact EFC GPP/SR files contain complete 2018–2024
days, while control compact files retain a leading rollover hour and omit the
last 2024 hour. The reader was corrected to detect the layout from hourly
time bounds and use the matching offset. The missing control hour has no
eligible observation on that final day. Corrected OSBS and SOAP EFC tasks
completed in the original array. Repair array `62955921` reran only ABBY and
JERC EFC (indices 1 and 3); both completed with exit code 0.

Plot job `62955161` waited for the original array to terminate and the repair
array to succeed. It requested shared QOS, 40 CPUs and 96 GB on one CPU node.
`scripts/validate_ppe2_top5_rankings.py` required all eight complete ranking
summaries before GNU Parallel launched 20 plot commands. All 20 commands
finished with exit value 0 and signal 0; the plot job completed with exit
code 0 in 1 minute 54 seconds. Raw Slurm outputs are under
`log/ppe2_top5_hydrothermal/` and the GNU Parallel job log is under
`analysis/ppe2_top5_hydrothermal/`.

## Output and checks

- `analysis/ppe2_top5_hydrothermal/ranking/`: eight JSON summaries and eight
  full 1,024-member CSV score tables.
- `analysis/ppe2_top5_hydrothermal/selected_pairs.csv`: all 20 matched pairs,
  individual fit scores, and figure paths.
- `figures/ppe2_top5_hydrothermal/<site>/rank_01` through `rank_05`: 81 PNG
  and 81 PDF plots plus provenance per pair (1,620 PNGs and 1,620 PDFs total).
- `analysis/ppe2_top5_hydrothermal/audit.json`: confirms eight rankings,
  20 packages, all figure counts, member identities, and agreement of plotted
  GPP/SR RMSE with the ranking scores. ABBY and SOAP hydrothermal and annual
  C/N examples were also visually inspected. No `HR_vr` files were generated.

The PNG/PDF figure collection is about 389 MB. This commit records the scripts,
numeric ranking outputs, pair index, audit, figure packages and provenance,
job logs, and this work log. Among the separately selected top five at each
site, mean EFC GPP RMSE is higher at all four sites. Mean EFC SR RMSE is lower
at JERC, OSBS, and SOAP and higher at ABBY. These fit summaries describe the
selected members; they are not an estimate of a site-wide EFC treatment effect.
