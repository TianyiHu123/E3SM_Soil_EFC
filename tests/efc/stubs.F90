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
    error stop 3    ! expected-failure signal for the harness
  end subroutine endrun
end module abortutils

! Controllable stand-in for elm_time_manager. The harness sets the clock fields
! to represent a startup or continuation segment, a configured stop date, a
! timestep length, and the active calendar, then calls efc_check_coverage /
! efc_prepare_record. This reflects the ACTUAL semantics used by the production
! code: get_curr_date returns the segment-current (end-of-step / at init the
! start) date; get_prev_date returns the beginning-of-interval date; stop_ymd is
! the configured run stop; get_calendar returns the calendar name.
!
! What the harness DOES validate: the module's coverage-containment arithmetic
! and date->record mapping for startup, continuation, midnight, year boundaries,
! and two timestep lengths. What it does NOT validate: ESMF clock internals or
! the live coupler advance sequence (those require a full ELM run).
module elm_time_manager
  implicit none
  character(len=*), public, parameter :: NO_LEAP_C = 'NO_LEAP'

  ! settable clock state (harness writes these)
  integer, public :: tm_curr_ymd  = 20190101   ! current date (segment begin at init)
  integer, public :: tm_curr_tod  = 0
  integer, public :: tm_prev_ymd  = 20190101   ! beginning-of-interval date (runtime)
  integer, public :: tm_prev_tod  = 0
  integer, public :: tm_stop_ymd  = 20250101   ! configured run stop (YYYYMMDD)
  integer, public :: tm_dtime     = 3600       ! timestep length (seconds)
  character(len=32), public :: tm_calendar = NO_LEAP_C

contains
  subroutine get_curr_date(yr, mon, day, tod)
    integer, intent(out) :: yr, mon, day, tod
    yr = tm_curr_ymd/10000; mon = mod(tm_curr_ymd/100,100); day = mod(tm_curr_ymd,100)
    tod = tm_curr_tod
  end subroutine get_curr_date

  subroutine get_prev_date(yr, mon, day, tod)
    integer, intent(out) :: yr, mon, day, tod
    yr = tm_prev_ymd/10000; mon = mod(tm_prev_ymd/100,100); day = mod(tm_prev_ymd,100)
    tod = tm_prev_tod
  end subroutine get_prev_date

  subroutine get_timemgr_defaults(calendar_out, start_ymd_out, start_tod_out, &
       ref_ymd_out, ref_tod_out, stop_ymd_out, stop_tod_out, nelapse_out, dtime_out)
    character(len=*), optional, intent(out) :: calendar_out
    integer, optional, intent(out) :: start_ymd_out, start_tod_out, ref_ymd_out
    integer, optional, intent(out) :: ref_tod_out, stop_ymd_out, stop_tod_out
    integer, optional, intent(out) :: nelapse_out, dtime_out
    if (present(stop_ymd_out)) stop_ymd_out = tm_stop_ymd
    if (present(dtime_out))    dtime_out    = tm_dtime
    if (present(calendar_out)) calendar_out = tm_calendar
  end subroutine get_timemgr_defaults

  integer function get_step_size()
    get_step_size = tm_dtime
  end function get_step_size

  function get_calendar() result(c)
    character(len=32) :: c
    c = tm_calendar
  end function get_calendar
end module elm_time_manager
