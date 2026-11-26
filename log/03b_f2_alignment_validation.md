# Phase 03B-F2 — Corrected DATM Year-Alignment Validation

**Campaign root:** `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc`
**Date:** 2026-11-25
**Status: PASS — forcing-year misalignment experimentally CONFIRMED and corrected.** Changing **only** the CLM1PT DATM `yearAlign` from 2019 to 2018 made the new-executable branch run **bitwise-identical** to the accepted Phase 03B-A branch simulation.
**Governance:** no source/OLMT edits, no rebuild, no modification of prior cases or restarts, no EFC, no commits; one new diagnostic job only.

## 1. Configuration change and preflight verification

A new independent case `ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC` was cloned from the 03B-D branch case (`create_clone`, no `--keepexe`) under `ABBY/restart_alignment/`. The OLMT-built executable was copied in (SHA256 `f0fd33c3c902e980726f4517de91f2441d982d3e79b7be45a918014b5ed2f845`, verified; no rebuild). The full 2019-01-01 branch initialization, SourceMods, scientific inputs, and the staged 2019 restart set (`elm.r`/`cpl.r`/`datm.rs1`/`elm.rh0`/`elm.rh1`, checksums matching the reference) were preserved.

**The only intended change** (in `user_nl_datm`, which survives `preview_namelists`):
```
Before:  streams = "datm.streams.txt.CLM1PT.ELM_USRDAT 2019 2018 2024 ", ...
After:   streams = "datm.streams.txt.CLM1PT.ELM_USRDAT 2018 2018 2024 ", ...
```
The effective generated `datm_in` after `preview_namelists` confirms `CLM1PT.ELM_USRDAT 2018 2018 2024`. Other streams (presaero, co2tseries, topo) unchanged.

Preflight (all pass): exe SHA256 `f0fd33c3…`; original `datm.rs1.2019-01-01.bin` unmodified (`e85573f9…`); corrected `yearAlign=2018`, `yearFirst=2018`, `yearLast=2024`; `RUN_TYPE=branch`, `RUN_REFDATE=2019-01-01`, `STOP_N=1`, `REST_N=1`, `DOUT_S=FALSE`; `finidat=' '` with `nrevsn=…elm.r.2019-01-01-00000.nc`; independent RUNDIR; no spinup dependency; `case.setup` generated the environment; rpointers stable across preview.

## 2. Slurm execution

| Item | Value |
|---|---|
| Script | `scripts/run_abby_2019_branch_alignfix_03bf2.slurm` (checksum-verified, foreground `srun`, logs retained) |
| Job ID | `62020807` |
| State / ExitCode | `COMPLETED` / `0:0`; elapsed `00:00:35` |
| Branch evidence | `cpl.log`: `restart file from rpointer= ABBY_ctrlvertsoc_annual_I20TRCNPRDCTCBC.cpl.r.2019-01-01-00000.nc`; `SUCCESSFUL TERMINATION` |
| Model dates | `20190102 → 20200101` (2019 calendar year) |
| Outputs | `elm.h1.2019-01-01-03600`, `elm.r.2020-01-01`; logs retained |

## 3. Actual DATM forcing-year evidence

`atm.log` confirms the fix works at the data level: DATM reads `CLM1PT_data/2019-01.nc, 2019-02.nc, 2019-03.nc, … 2019-10.nc` — the **2019** monthly sequence throughout the run, including the first coupling steps. This is in direct contrast to the uncorrected 03B-D run, which read `2018-01.nc, 2018-02.nc, …`. The corrected `yearAlign=2018` maps model-year 2019 → data-year 2019, exactly as the `shr_stream_findBounds` formula (Phase 03B-F1 §2) predicts and as the accepted control (03B-A) does.

## 4. Corrected-versus-original numerical comparisons

Aligned by decoded `time_bounds`, 8760 calendar-2019 hourly intervals. Tool: `scripts/compare_alignfix_03bf2.py`; results in `log/03b_f2_comparison_summary.json`.

**03B-F2 (corrected) vs 03B-A (orig exe, correct `yearAlign=2018`): BITWISE IDENTICAL.**

| Var | max abs diff | RMSE | frac exact |
|---|---|---|---|
| TSOI | 0.0 | 0.0 | 1.0000 |
| H2OSOI | 0.0 | 0.0 | 1.0000 |
| T_SCALAR | 0.0 | 0.0 | 1.0000 |
| W_SCALAR | 0.0 | 0.0 | 1.0000 |
| O_SCALAR | 0.0 | 0.0 | 1.0000 |
| K_LITR1 / K_LITR2 / K_LITR3 | 0.0 | 0.0 | 1.0000 |
| LITR3C | 0.0 | 0.0 | 1.0000 |
| HR | 0.0 | 0.0 | 1.0000 |

Global max abs diff = **0.0**; all variables exactly equal over all 8760 hours. The **2020-01-01 ELM restart** vs 03B-A: **420 physical arrays, max abs diff 0.0, 0 nonzero** — bitwise-identical final model state.

**03B-F2 (corrected) vs 03B-D (new exe, wrong `yearAlign=2019`): the full gap persists** — TSOI max 19.54 K (RMSE 2.26), H2OSOI 0.357, W_SCALAR 1.0, LITR3C 3.76 — numerically identical to the original 03B-A-vs-03B-D divergence. This shows the entire ~19.5 K discrepancy was produced by the one-year forcing shift and is removed by correcting `yearAlign`.

## 5. Root-cause confirmation

**The forcing-alignment root cause (Phase 03B-F1 H1) is experimentally CONFIRMED.** Correcting only `yearAlign` (2019→2018), with everything else held constant, (a) made DATM read 2019 forcing (atm.log), and (b) made the new-executable branch run reproduce the original-executable branch run **bitwise** over the full year and in the 2020 restart. The residual divergence is exactly zero.

This also settles the earlier phases:
- **Phase 03B-E's "executables are code-identical"** is reinforced — once the forcing is aligned, the two code-identical binaries produce bitwise-identical output.
- **Phase 03B-E's H3 "run-to-run numerical non-determinism" is refuted** — there is no non-determinism; the single-rank branch runs are bitwise-reproducible when the forcing year matches. The hour-1 identity that misled 03B-E was the restored DATM buffer (03B-F1 H2); the hour-2 divergence was the `yearAlign` mismatch, not floating-point chaos.
- **Phase 03B-D's "executable/initialization effect"** attribution is superseded: neither the executable nor startup-vs-branch init caused the divergence — the DATM `yearAlign` did.

## 6. Recommended OLMT correction and implications

**OLMT fix (Phase 03B-F3, requires separate approval; not implemented here).** In `elm-olmt-efc/model_ELM/main.py::get_forcing`, line ~695 unconditionally sets `self.met_alignyear = self.startyear`. This is correct only when `startyear == met_startyear`. For a cycling transient initialized at a year later than the met first year (the external-`finidat`/startup workflow), it must instead keep `yearAlign == yearFirst` (i.e. `met_alignyear = met_startyear`), so model-year→data-year stays identity-mapped. The minimal change is to set `met_alignyear = met_startyear` for `20TR`/cycling transients (equivalently, derive it so the model start year maps to its matching data year). This is a general fix for all external-init transients, not ABBY-specific.

**Implications for existing artifacts:**
- **03B-C (OLMT startup transient)** and **03B-D (branch diagnostic)** were both driven by 2018 forcing (`yearAlign=2019`) and must be regenerated with the corrected alignment before any scientific use.
- **03B-A** (original-exe branch) and the **Phase 03 annual control** used `yearAlign=2018` and are correct — no change needed.
- **Phase 02 EFC forcing** is a separate artifact and is unaffected.

**Implications for Phase 04 EFC (critical):** the EFC experiment initializes at 2019 through the OLMT external-`finidat` path, so the `yearAlign` fix must be in place first; otherwise the EFC treatment would be forced with 2018–2023 weather instead of 2019–2024, confounding the lignin signal with a one-year climate shift. With the fix, EFC-ON vs a same-build, same-init, same-(corrected)-alignment EFC-OFF baseline is expected to isolate the lignin effect cleanly (and, per this phase, be bitwise-reproducible aside from the EFC change).

---

### Deliverables
- `log/03b_f2_alignment_validation.md` (this report)
- `log/03b_f2_comparison_summary.json` (machine-readable comparisons)
- `scripts/compare_alignfix_03bf2.py`, `scripts/run_abby_2019_branch_alignfix_03bf2.slurm`
- Corrected case `case/ABBY/restart_alignment/ABBY_ctrlvertsoc_restart_alignfix_I20TRCNPRDCTCBC` + outputs; job `62020807`.

**Status: PASS — root cause confirmed; the corrected run bitwise-reproduces the accepted control.** Stopping for owner review. Phase 03B-F3 (OLMT code correction) requires separate approval.
