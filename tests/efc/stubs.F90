! Minimal non-time-manager stand-ins for the ELM modules EfcLigninForcingMod
! depends on. The elm_time_manager is provided by the ESMF-backed adapter
! (clock_adapter.F90) so both the NetCDF reader harness and the clock conformity
! harness compile the REAL production module against the pinned ESMF backend.
module shr_kind_mod
  integer, parameter :: shr_kind_r8 = selected_real_kind(12)
end module shr_kind_mod

module shr_log_mod
contains
  pure function shr_log_errMsg(file, line) result(s)
    character(len=*), intent(in) :: file
    integer,          intent(in) :: line
    character(len=256) :: s
    write(s,'(a,a,i0)') ' ['//trim(file)//':', '', line
  end function shr_log_errMsg
end module shr_log_mod

module abortutils
contains
  subroutine endrun(msg)
    character(len=*), intent(in), optional :: msg
    if (present(msg)) write(0,'(a)') 'ENDRUN: '//trim(msg)
    error stop 3    ! expected-failure signal for the harness
  end subroutine endrun
end module abortutils
