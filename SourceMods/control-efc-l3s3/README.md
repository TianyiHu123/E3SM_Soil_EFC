# control-efc-l3s3 — LITR3+SOIL3 EFC profile

**Baseline copy:** `SourceMods/control-efc/src.elm/` (accepted LITR3-only EFC).  
**Scientific change:** `src.elm/DecompCascadeCNMod.F90` only, in the `use_vertsoilc` rate loop.

When `use_efc_lignin` is true, the same prescribed EFC lignin scalar replaces `t_scalar*w_scalar` for:

- `i_litr3` with native `k_l3`
- `i_soil3` with native `k_s3`

Depth, oxygen, timestep conversion, transfer fractions, C/N/P accounting, `is_lignin(i_soil3)`, the non-vertical branch, and default-OFF arithmetic are unchanged. SOIL3 turnover is of the **whole** pool (LITR3- and SOIL2-derived carbon are not distinguished).

This profile requires a **distinct executable**. Do not reuse `build/efc_compile_followup/bld/e3sm.exe`. OLMT compiles only when `[machine] exeroot` is empty; a nonempty path reuses that binary.

The accepted LITR3-only tree `SourceMods/control-efc/` must remain unmodified.
