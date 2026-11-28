#!/usr/bin/env bash
# EFC reader/date-logic test harness (standalone, no ELM run).
# Compiles the REAL EfcLigninForcingMod.F90 against lightweight stubs and a
# driver, using synthetic NetCDF files. Each case is a separate process:
#   valid/off_* cases must exit 0 (PASS); reject cases must abort (endrun).
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SM="$HERE/../../SourceMods/control-efc/src.elm"
WORK="$HERE/_work"
DATA="$WORK/data"
PY="${EFC_PY:-/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python}"
FC="${FC:-gfortran}"

rm -rf "$WORK"; mkdir -p "$DATA"
cd "$WORK" || exit 2

echo "== 1. generate synthetic NetCDF =="
"$PY" "$HERE/make_synthetic_efc.py" "$DATA" || { echo "python gen failed"; exit 2; }
ls -1 "$DATA"

echo "== 2. locate netcdf-fortran =="
NFCONF="$(command -v nf-config || true)"
if [ -n "$NFCONF" ]; then
  NF_FFLAGS="$("$NFCONF" --fflags)"
  NF_FLIBS="$("$NFCONF" --flibs)"
else
  # fall back to nc-config / common env vars
  NCCONF="$(command -v nc-config || true)"
  NF_FFLAGS="${NETCDF_FORTRAN_INC:+-I$NETCDF_FORTRAN_INC} ${NETCDF_INC:+-I$NETCDF_INC}"
  NF_FLIBS="${NETCDF_FORTRAN_LIB:+-L$NETCDF_FORTRAN_LIB} ${NETCDF_LIB:+-L$NETCDF_LIB} -lnetcdff -lnetcdf"
fi
echo "FC=$FC"
echo "NF_FFLAGS=$NF_FFLAGS"
echo "NF_FLIBS=$NF_FLIBS"

# derive the netcdf lib dir(s) for runtime loader + rpath
NF_LIBDIRS="$(echo "$NF_FLIBS" | tr ' ' '\n' | sed -n 's/^-L//p' | tr '\n' ':')"
RPATH=""
for d in $(echo "$NF_FLIBS" | tr ' ' '\n' | sed -n 's/^-L//p'); do RPATH="$RPATH -Wl,-rpath,$d"; done
export LD_LIBRARY_PATH="${NF_LIBDIRS}${LD_LIBRARY_PATH:-}"

echo "== 3. compile (stubs -> module -> driver) =="
echo "compiler: $($FC --version 2>&1 | head -1)"
echo "flags: -O0 -g -ffree-line-length-none $NF_FFLAGS"
$FC -O0 -g -ffree-line-length-none -c "$HERE/stubs.F90"            || { echo "compile stubs FAILED"; exit 2; }
$FC -O0 -g -ffree-line-length-none $NF_FFLAGS -c "$SM/EfcLigninForcingMod.F90" \
      || { echo "compile EfcLigninForcingMod FAILED"; exit 2; }
$FC -O0 -g -ffree-line-length-none $NF_FFLAGS -c "$HERE/efc_test_driver.F90" \
      || { echo "compile driver FAILED"; exit 2; }
$FC -O0 -g *.o -o efc_test_driver $NF_FLIBS $RPATH || { echo "link FAILED"; exit 2; }
echo "build OK"

echo "== 4. run cases =="
PASS=0; FAILN=0
run_expect() {  # name  expected_exit_class(0=ok, nz=reject)
  local name="$1" cls="$2"
  rm -f efc_lignin.nml
  ./efc_test_driver "$name" "$DATA" >out.$name 2>&1
  local rc=$?
  if [ "$cls" = "0" ]; then
    if [ $rc -eq 0 ] && grep -q "^PASS" out.$name; then
      echo "  ok   $name (exit 0)"; PASS=$((PASS+1))
    else
      echo "  FAIL $name (expected pass, exit=$rc)"; sed 's/^/      /' out.$name; FAILN=$((FAILN+1))
    fi
  else
    if [ $rc -ne 0 ] && grep -q "^ENDRUN" out.$name; then
      echo "  ok   $name (rejected, exit=$rc)"; PASS=$((PASS+1))
    else
      echo "  FAIL $name (expected reject, exit=$rc)"; sed 's/^/      /' out.$name; FAILN=$((FAILN+1))
    fi
  fi
}

# pass-expected
for c in off_missing off_explicit_unusable valid valid_float offset_repr negoffset \
         partial_year lev12 constant_layer \
         contained_run partial_year_run offset_run short_contained \
         clock_startup clock_continuation clock_midnight clock_yearboundary; do
  run_expect "$c" 0
done
# reject-expected (malformed config/time/dims/values + uncovered segments)
for c in malformed_nml on_empty_path on_missing_file \
         uncovered_begin uncovered_end badcalendar_run \
         badcal badunits nonmidnight frac negfrac dup gap reorder \
         dimorder levrev levperm levfrac badlev range nan; do
  run_expect "$c" nz
done

echo "== summary (Fortran reader/clock): PASS=$PASS FAIL=$FAILN =="

echo "== 5. site-preparation tests (exporter/validator; ABBY regression + synthetic JERC) =="
SITE_RC=0
"$PY" "$HERE/efc_site_prep_test.py" --python "$PY" || SITE_RC=$?
echo "== site-prep exit: $SITE_RC =="

if [ $FAILN -eq 0 ] && [ $SITE_RC -eq 0 ]; then
  echo "ALL EFC TESTS PASSED"; exit 0
else
  echo "EFC TESTS FAILED (fortran_fail=$FAILN site_rc=$SITE_RC)"; exit 1
fi
