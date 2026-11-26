! Minimal stand-ins for the ELM modules EfcLigninForcingMod depends on, so the
! real module can be compiled and exercised outside the full model.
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
    ! Signal expected-failure cases to the harness via nonzero exit.
    error stop 3
  end subroutine endrun
end module abortutils
