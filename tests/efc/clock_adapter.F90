! Thin elm_time_manager ADAPTER backed by the PINNED ESMF clock backend, for the
! EFC clock-integration conformity test. It implements exactly the interfaces
! the production EfcLigninForcingMod calls, with behavior that mirrors the real
! pinned elm_time_manager:
!   * a single module ESMF_Clock (the "live" clock), NO_LEAP calendar;
!   * get_curr_date / get_prev_date / get_start_date from the clock
!     (prevTime derived by ESMF from currTime and timeStep);
!   * is_first_step() = (advanceCount == 0);
!   * get_clock(clock) copies timeStep/start/stop/ref onto a SUPPLIED clock
!     (destination-object semantics; does NOT copy currTime), matching the pinned
!     get_clock;
!   * get_timemgr_defaults ABORTS (mirrors the post-initialization restriction).
! Startup vs restart is represented by the harness: a restart advances the clock
! once before "initialization returns" (as timemgr_restart does). This validates
! the production helper's clock arithmetic against the real ESMF backend; it does
! NOT validate the ELM coupler driver loop or NetCDF I/O.
module elm_time_manager
  use ESMF
  implicit none
  private
  public :: NO_LEAP_C
  public :: get_curr_date, get_prev_date, get_start_date, is_first_step
  public :: get_calendar, get_clock, get_timemgr_defaults
  ! harness controls (not part of the production API):
  public :: tmadapter_init, tmadapter_advance, tmadapter_calendar_override

  character(len=*), parameter :: NO_LEAP_C = 'NO_LEAP'

  type(ESMF_Clock),    save :: live_clock
  type(ESMF_Calendar), save :: nl_cal
  logical, save :: initialized = .false.
  character(len=32), save :: cal_name = NO_LEAP_C

contains

  subroutine chk(rc, where)
    integer, intent(in) :: rc
    character(len=*), intent(in) :: where
    if (rc /= ESMF_SUCCESS) then
       write(0,*) 'ESMF adapter error at ', trim(where), ' rc=', rc
       error stop 9
    end if
  end subroutine chk

  subroutine tmadapter_init(start_ymd, start_tod, stop_ymd, stop_tod, dt_sec, is_restart)
    ! Build the live ESMF clock for a startup or restart segment. For a restart,
    ! advance once (as timemgr_restart does) so the first resumed interval is the
    ! post-advance interval.
    integer, intent(in) :: start_ymd, start_tod, stop_ymd, stop_tod, dt_sec
    logical, intent(in) :: is_restart
    type(ESMF_Time) :: t0, t1
    type(ESMF_TimeInterval) :: dt
    integer :: rc
    if (.not. initialized) then
       call ESMF_Initialize(defaultCalKind=ESMF_CALKIND_NOLEAP, rc=rc); call chk(rc,'Initialize')
       nl_cal = ESMF_CalendarCreate(ESMF_CALKIND_NOLEAP, name='efc_nl', rc=rc); call chk(rc,'CalCreate')
       initialized = .true.
    end if
    call ESMF_TimeSet(t0, yy=start_ymd/10000, mm=mod(start_ymd/100,100), dd=mod(start_ymd,100), &
         s=start_tod, calendar=nl_cal, rc=rc); call chk(rc,'TimeSet start')
    call ESMF_TimeSet(t1, yy=stop_ymd/10000, mm=mod(stop_ymd/100,100), dd=mod(stop_ymd,100), &
         s=stop_tod, calendar=nl_cal, rc=rc); call chk(rc,'TimeSet stop')
    call ESMF_TimeIntervalSet(dt, s=dt_sec, rc=rc); call chk(rc,'IntervalSet')
    live_clock = ESMF_ClockCreate(timeStep=dt, startTime=t0, stopTime=t1, rc=rc); call chk(rc,'ClockCreate')
    if (is_restart) call ESMF_ClockAdvance(live_clock, rc=rc)   ! restart advance
  end subroutine tmadapter_init

  subroutine tmadapter_advance()
    integer :: rc
    call ESMF_ClockAdvance(live_clock, rc=rc); call chk(rc,'Advance')
  end subroutine tmadapter_advance

  subroutine tmadapter_calendar_override(name)
    character(len=*), intent(in) :: name
    cal_name = name
  end subroutine tmadapter_calendar_override

  subroutine get_curr_date(yr, mon, day, tod)
    integer, intent(out) :: yr, mon, day, tod
    type(ESMF_Time) :: t; integer :: rc
    call ESMF_ClockGet(live_clock, currTime=t, rc=rc); call chk(rc,'Get curr')
    call ESMF_TimeGet(t, yy=yr, mm=mon, dd=day, s=tod, rc=rc); call chk(rc,'TimeGet curr')
  end subroutine get_curr_date

  subroutine get_prev_date(yr, mon, day, tod)
    integer, intent(out) :: yr, mon, day, tod
    type(ESMF_Time) :: t; integer :: rc
    call ESMF_ClockGet(live_clock, prevTime=t, rc=rc); call chk(rc,'Get prev')
    call ESMF_TimeGet(t, yy=yr, mm=mon, dd=day, s=tod, rc=rc); call chk(rc,'TimeGet prev')
  end subroutine get_prev_date

  subroutine get_start_date(yr, mon, day, tod)
    integer, intent(out) :: yr, mon, day, tod
    type(ESMF_Time) :: t; integer :: rc
    call ESMF_ClockGet(live_clock, startTime=t, rc=rc); call chk(rc,'Get start')
    call ESMF_TimeGet(t, yy=yr, mm=mon, dd=day, s=tod, rc=rc); call chk(rc,'TimeGet start')
  end subroutine get_start_date

  logical function is_first_step()
    integer(ESMF_KIND_I8) :: n; integer :: rc
    call ESMF_ClockGet(live_clock, advanceCount=n, rc=rc); call chk(rc,'Get advanceCount')
    is_first_step = (n == 0_ESMF_KIND_I8)
  end function is_first_step

  function get_calendar() result(c)
    character(len=32) :: c
    c = cal_name
  end function get_calendar

  subroutine get_clock(clock)
    ! destination-object semantics: deliver the live clock's bounds + timeStep on
    ! the SUPPLIED clock (not currTime), matching the pinned get_clock contract.
    ! ESMF 8.9 forbids ESMF_ClockSet of start/stop/timeStep on an existing clock
    ! (rc=556), so the destination is (re)created from the live fields; the live
    ! clock is only READ. The previously-held destination handle is released.
    type(ESMF_Clock), intent(inout) :: clock
    type(ESMF_TimeInterval) :: step; type(ESMF_Time) :: s0, s1, r0; integer :: rc
    call ESMF_ClockGet(live_clock, timeStep=step, startTime=s0, stopTime=s1, refTime=r0, rc=rc)
    call chk(rc,'get_clock Get')
    call ESMF_ClockDestroy(clock, rc=rc)   ! release the caller's seed clock
    clock = ESMF_ClockCreate(timeStep=step, startTime=s0, stopTime=s1, refTime=r0, &
                             name='efc_get_clock', rc=rc)
    call chk(rc,'get_clock Create')
  end subroutine get_clock

  subroutine get_timemgr_defaults(calendar_out, start_ymd_out, start_tod_out, &
       ref_ymd_out, ref_tod_out, stop_ymd_out, stop_tod_out, nelapse_out, dtime_out)
    ! Mirrors the pinned restriction: aborts once the time manager is initialized.
    character(len=*), optional, intent(out) :: calendar_out
    integer, optional, intent(out) :: start_ymd_out, start_tod_out, ref_ymd_out
    integer, optional, intent(out) :: ref_tod_out, stop_ymd_out, stop_tod_out
    integer, optional, intent(out) :: nelapse_out, dtime_out
    write(0,*) 'ADAPTER: get_timemgr_defaults called after initialization (FORBIDDEN)'
    error stop 7
  end subroutine get_timemgr_defaults

end module elm_time_manager
