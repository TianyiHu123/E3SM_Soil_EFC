#!/usr/bin/env bash
# EFC test harness (standalone; no ELM run). Compiles the REAL production
# EfcLigninForcingMod against the ESMF-backed elm_time_manager adapter
# (clock_adapter.F90) + the pinned ESMF backend + netcdf-fortran, then:
#   (1) NetCDF reader / record-mapping / layer / value cases (efc_test_driver);
#   (2) ESMF clock conformity cases (run_clock_conformity.sh);
#   (3) Python site-preparation cases (efc_site_prep_test.py).
# Uses the pinned ESMF's own gfortran so .mod artifacts are compatible.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SM="$HERE/../../SourceMods/control-efc/src.elm"
WORK="$HERE/_work"
DATA="$WORK/data"
PY="${EFC_PY:-/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python}"
ESMF_MK="${EFC_ESMF_MK:-/global/common/software/e3sm/anaconda_envs/e3smu_1_13_0/pm-cpu/spack/opt/spack/linux-sles15-zen3/gcc-14/esmf-8.9.1-vtldg266g5hdraqndqnqg3fo2ke6xty2/lib/esmf.mk}"

rm -rf "$WORK"; mkdir -p "$DATA"; cd "$WORK" || exit 2

echo "== 1. generate synthetic NetCDF =="
"$PY" "$HERE/make_synthetic_efc.py" "$DATA" || { echo "python gen failed"; exit 2; }

echo "== 2. toolchain =="
[ -f "$ESMF_MK" ] || { echo "ESMF_MK not found: $ESMF_MK"; exit 2; }
FC=$(grep -E '^ESMF_F90COMPILER=' "$ESMF_MK"|cut -d= -f2-)
CP=$(grep -E '^ESMF_F90COMPILEPATHS=' "$ESMF_MK"|cut -d= -f2-)
CO=$(grep -E '^ESMF_F90COMPILEOPTS=' "$ESMF_MK"|cut -d= -f2-)
LP=$(grep -E '^ESMF_F90LINKPATHS=' "$ESMF_MK"|cut -d= -f2-)
RP=$(grep -E '^ESMF_F90LINKRPATHS=' "$ESMF_MK"|cut -d= -f2-)
LL=$(grep -E '^ESMF_F90ESMFLINKLIBS=' "$ESMF_MK"|cut -d= -f2-)
NF_FFLAGS="$(nf-config --fflags 2>/dev/null)"; NF_FLIBS="$(nf-config --flibs 2>/dev/null)"
for d in $(echo "$LP $NF_FLIBS"|tr ' ' '\n'|sed -n 's/^-L//p'); do export LD_LIBRARY_PATH="$d:${LD_LIBRARY_PATH:-}"; done
export MPICH_GPU_SUPPORT_ENABLED=0
echo "compiler: $($FC --version 2>&1 | head -1)"
echo "ESMF: $ESMF_MK"
echo "flags: $CO + nf-config"

echo "== 3. compile (stubs -> adapter -> module -> driver) =="
$FC $CO -c "$HERE/stubs.F90"                         || { echo "compile stubs FAILED"; exit 2; }
$FC $CO $CP -c "$HERE/clock_adapter.F90"             || { echo "compile adapter FAILED"; exit 2; }
$FC $CO $CP $NF_FFLAGS -c "$SM/EfcLigninForcingMod.F90" || { echo "compile module FAILED"; exit 2; }
$FC $CO $CP -c "$HERE/efc_test_driver.F90"           || { echo "compile driver FAILED"; exit 2; }
$FC *.o -o efc_test_driver $LP $RP $LL $NF_FLIBS     || { echo "link FAILED"; exit 2; }
echo "build OK"

echo "== 4. run reader cases =="
PASS=0; FAILN=0
run_expect() {
  local name="$1" cls="$2"
  rm -f efc_lignin.nml
  ./efc_test_driver "$name" "$DATA" >out.$name 2>&1; local rc=$?
  if [ "$cls" = "0" ]; then
    if [ $rc -eq 0 ] && grep -q "^PASS" out.$name; then echo "  ok   $name"; PASS=$((PASS+1))
    else echo "  FAIL $name (expected pass, exit=$rc)"; sed 's/^/      /' out.$name; FAILN=$((FAILN+1)); fi
  else
    if [ $rc -ne 0 ] && grep -q "^ENDRUN" out.$name; then echo "  ok   $name (rejected)"; PASS=$((PASS+1))
    else echo "  FAIL $name (expected reject, exit=$rc)"; sed 's/^/      /' out.$name; FAILN=$((FAILN+1)); fi
  fi
}
for c in off_missing off_explicit_unusable valid valid_float offset_repr negoffset \
         partial_year lev12 constant_layer; do run_expect "$c" 0; done
for c in malformed_nml on_empty_path on_missing_file \
         badcal badunits nonmidnight aprday31 tzsuffix frac negfrac dup gap reorder \
         dimorder levrev levperm levfrac badlev range nan; do run_expect "$c" nz; done
echo "== reader summary: PASS=$PASS FAIL=$FAILN =="

echo "== 5. ESMF clock conformity =="
CLOCK_RC=0; bash "$HERE/run_clock_conformity.sh" || CLOCK_RC=$?

echo "== 6. site-preparation (ABBY regression + synthetic JERC) =="
SITE_RC=0; "$PY" "$HERE/efc_site_prep_test.py" --python "$PY" || SITE_RC=$?

echo "== TOTALS: reader_fail=$FAILN clock_rc=$CLOCK_RC site_rc=$SITE_RC =="
if [ $FAILN -eq 0 ] && [ $CLOCK_RC -eq 0 ] && [ $SITE_RC -eq 0 ]; then
  echo "ALL EFC TESTS PASSED"; exit 0
else
  echo "EFC TESTS FAILED"; exit 1
fi
