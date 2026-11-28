#!/usr/bin/env bash
# Stage-A clock conformity test: compiles the PRODUCTION EfcLigninForcingMod
# against an ESMF-backed elm_time_manager adapter (clock_adapter.F90) using the
# PINNED ESMF clock backend, and exercises efc_forcing_date / efc_check_coverage.
# Negative cases are checked for the INTENDED diagnostic category, not just a
# nonzero exit. Reuses the pinned ESMF's own gfortran (14.3) so .mod artifacts
# are compatible with the netcdf-fortran used by the module's `use netcdf`.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SM="$HERE/../../SourceMods/control-efc/src.elm"
WORK="$HERE/_work_clock"
rm -rf "$WORK"; mkdir -p "$WORK"; cd "$WORK" || exit 2

ESMF_MK="${EFC_ESMF_MK:-/global/common/software/e3sm/anaconda_envs/e3smu_1_13_0/pm-cpu/spack/opt/spack/linux-sles15-zen3/gcc-14/esmf-8.9.1-vtldg266g5hdraqndqnqg3fo2ke6xty2/lib/esmf.mk}"
if [ ! -f "$ESMF_MK" ]; then echo "ESMF_MK not found: $ESMF_MK"; exit 2; fi
FC=$(grep -E '^ESMF_F90COMPILER=' "$ESMF_MK"|cut -d= -f2-)
CP=$(grep -E '^ESMF_F90COMPILEPATHS=' "$ESMF_MK"|cut -d= -f2-)
CO=$(grep -E '^ESMF_F90COMPILEOPTS=' "$ESMF_MK"|cut -d= -f2-)
LP=$(grep -E '^ESMF_F90LINKPATHS=' "$ESMF_MK"|cut -d= -f2-)
RP=$(grep -E '^ESMF_F90LINKRPATHS=' "$ESMF_MK"|cut -d= -f2-)
LL=$(grep -E '^ESMF_F90ESMFLINKLIBS=' "$ESMF_MK"|cut -d= -f2-)
# netcdf-fortran (for the module's `use netcdf`)
NF_FFLAGS="$(nf-config --fflags 2>/dev/null)"; NF_FLIBS="$(nf-config --flibs 2>/dev/null)"
for d in $(echo "$LP $NF_FLIBS"|tr ' ' '\n'|sed -n 's/^-L//p'); do export LD_LIBRARY_PATH="$d:${LD_LIBRARY_PATH:-}"; done
for d in $(echo "$LP"|tr ' ' '\n'|sed -n 's/^-L//p'); do true; done
export MPICH_GPU_SUPPORT_ENABLED=0

echo "== compiler =="; "$FC" --version 2>&1 | head -1
echo "== ESMF: $ESMF_MK =="
echo "== compile (adapter -> stubs(non-time) -> module -> driver) =="
# only the non-time-manager stubs (kind/log/abort); the adapter IS elm_time_manager
cat > ntstubs.F90 <<'EOF'
module shr_kind_mod
  integer, parameter :: shr_kind_r8 = selected_real_kind(12)
end module
module shr_log_mod
contains
  pure function shr_log_errMsg(f,l) result(s)
    character(len=*),intent(in)::f; integer,intent(in)::l; character(len=256)::s
    write(s,'(a,i0)') ' ['//trim(f)//':',l
  end function
end module
module abortutils
contains
  subroutine endrun(msg)
    character(len=*),intent(in),optional::msg
    if(present(msg)) write(0,'(a)') 'ENDRUN: '//trim(msg)
    error stop 3
  end subroutine
end module
EOF
$FC $CO -c ntstubs.F90 || { echo "compile ntstubs FAILED"; exit 2; }
$FC $CO $CP -c "$HERE/clock_adapter.F90" || { echo "compile adapter FAILED"; exit 2; }
$FC $CO $CP $NF_FFLAGS -c "$SM/EfcLigninForcingMod.F90" || { echo "compile module FAILED"; exit 2; }
$FC $CO $CP -c "$HERE/efc_clock_conformity.F90" || { echo "compile driver FAILED"; exit 2; }
$FC *.o -o conf $LP $RP $LL $NF_FLIBS || { echo "link FAILED"; exit 2; }
echo "build OK"

PASS=0; FAILN=0
# run_case <name> <expect: pass | ENDRUN_tag | ADAPTER_tag>
run_case() {
  local name="$1" expect="$2"
  ./conf "$name" > out.$name 2>&1; local rc=$?
  if [ "$expect" = "pass" ]; then
    if [ $rc -eq 0 ] && grep -q "^PASS" out.$name; then
      echo "  ok   $name (pass)"; PASS=$((PASS+1))
    else
      echo "  FAIL $name (expected pass rc=$rc)"; sed 's/^/      /' out.$name; FAILN=$((FAILN+1))
    fi
  else
    # expect a specific diagnostic substring (category), not just nonzero exit
    if [ $rc -ne 0 ] && grep -q "$expect" out.$name; then
      echo "  ok   $name (rejected: matched '$expect')"; PASS=$((PASS+1))
    else
      echo "  FAIL $name (expected reject w/ '$expect', rc=$rc)"; sed 's/^/      /' out.$name; FAILN=$((FAILN+1))
    fi
  fi
}

echo "== run clock cases =="
run_case initial_step_zero            pass
run_case first_ordinary               pass
run_case continuation_entry           pass
run_case continuation_crossmidnight   pass
run_case midnight_stop                pass
run_case nonmidnight_stop             pass
run_case two_timesteps                pass
run_case off_no_clock                 pass
# negative, with intended diagnostic category:
run_case uncovered_begin   "coverage does not contain execution segment"
run_case uncovered_end     "coverage does not contain execution segment"
run_case nonmidnight_stop_uncovered "coverage does not contain execution segment"
run_case forbidden_defaults "FORBIDDEN"

echo "== clock conformity summary: PASS=$PASS FAIL=$FAILN =="
[ $FAILN -eq 0 ] && { echo "ALL CLOCK CONFORMITY TESTS PASSED"; exit 0; } || exit 1
