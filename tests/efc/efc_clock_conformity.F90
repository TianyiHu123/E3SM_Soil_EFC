program efc_clock_conformity
  ! Stage-A clock conformity test: exercises the PRODUCTION helpers
  ! efc_forcing_date and efc_check_coverage against the PINNED ESMF clock backend
  ! via the elm_time_manager adapter (clock_adapter.F90). Each case is a separate
  ! process: exit 0 = pass; nonzero = fail/abort. For negative cases the harness
  ! checks the specific diagnostic category (via a tag on stderr/stdout emitted by
  ! the module before endrun), not merely a nonzero exit.
  !
  ! WHAT THIS IS (accurate scope): these are standalone ESMF 8.9.1 clock-backed
  ! ADAPTER tests of the production EFC helper logic. They are DISTINCT from:
  !   * the production ELM time-manager backend (esmf_wrf_timemgr), which is what
  !     the real model links;
  !   * the production compile/link result (verified separately by the isolated
  !     CPU build); and
  !   * a live ELM execution (the EFC-OFF transient run, Phase 04C section 5).
  ! The adapter's get_clock RE-CREATES the destination clock (ESMF 8.9.1 forbids
  ! ESMF_ClockSet of bounds, rc=556), whereas the production get_clock follows the
  ! pinned ELM copy-onto-supplied-clock implementation. The helper logic under
  ! test (startup/continuation date selection, stopTime-timeStep coverage) is the
  ! same production code in both paths.
  !
  ! The forcing state (efc_date_keys/efc_day0/efc_ndays) is populated directly for
  ! a known no-leap coverage window, so this test isolates clock/coverage logic;
  ! the NetCDF reader is validated separately by run_efc_tests.sh.
  use EfcLigninForcingMod
  use elm_time_manager, only : tmadapter_init, tmadapter_advance, &
                               tmadapter_calendar_override, is_first_step, &
                               get_prev_date, get_start_date, get_curr_date
  implicit none

  character(len=64) :: cse
  integer :: y, m, d
  integer :: py, pm, pd, ptod, sy, sm, sd, stod

  call get_command_argument(1, cse)

  select case (trim(cse))

  ! coverage 2019-01-01 .. 2024-12-31 (2190 no-leap days) populated below.

  case ('initial_step_zero')
     ! startup, nstep==0: the production helper MUST select the START date via
     ! the is_first_step branch, NOT blindly return get_prev_date. (In the ELM
     ! esmf_wrf_timemgr the step-0 prevTime can be the preceding day; the helper
     ! must not depend on it.) We assert: is_first_step() is true, efc_forcing_date
     ! equals the start date, and it equals get_start_date (the branch actually
     ! taken) -- independent of get_prev_date.
     call setup_forcing()
     call tmadapter_init(20190101, 0, 20250101, 0, 3600, .false.)
     if (.not. is_first_step()) call fail('precondition: should be first step (nstep==0)')
     call get_start_date(sy,sm,sd,stod)
     call efc_forcing_date(y,m,d)
     call expect_date('initial_step_zero', y,m,d, 2019,1,1)
     call expect_date('initial_step_zero==start', y,m,d, sy,sm,sd)
     call pass('initial_step_zero')

  case ('first_ordinary')
     ! after one advance (first ordinary step), interval start = 2019-01-01
     call setup_forcing()
     call tmadapter_init(20190101, 0, 20250101, 0, 3600, .false.)
     call tmadapter_advance()                 ! first ordinary step (nstep=1)
     call efc_forcing_date(y,m,d)
     call expect_date('first_ordinary', y,m,d, 2019,1,1)
     call pass('first_ordinary')

  case ('continuation_entry')
     ! restart: adapter advances once before init returns; first resumed interval
     ! begins at the restart date (2022-07-04), NOT one step earlier.
     call setup_forcing()
     call tmadapter_init(20220704, 0, 20250101, 0, 3600, .true.)   ! restart advance
     if (is_first_step()) call fail('precondition: restart should not be nstep==0')
     call efc_forcing_date(y,m,d)
     call expect_date('continuation_entry', y,m,d, 2022,7,4)
     call pass('continuation_entry')

  case ('continuation_crossmidnight')
     ! continuation; advance until the interval crosses into a new day, confirm
     ! coverage-begin (efc_forcing_date) and runtime selection agree on the day.
     call setup_forcing()
     call tmadapter_init(20191231, 0, 20200110, 0, 3600, .true.)
     ! after restart advance, prev interval begins 2019-12-31; advance across midnight
     call efc_forcing_date(y,m,d); call expect_date('cross begin', y,m,d, 2019,12,31)
     call advance_to_prevdate(20200101)       ! advance until interval begins 2020-01-01
     call efc_forcing_date(y,m,d); call expect_date('cross runtime', y,m,d, 2020,1,1)
     call pass('continuation_crossmidnight')

  case ('midnight_stop')
     ! stop at 2020-01-01 00:00 (midnight): final interval begins 2019-12-31;
     ! coverage must NOT require a 2020-01-01 record. Forcing covers exactly
     ! 2019-01-01..2019-12-31 (one year). Startup segment.
     call setup_forcing_window(2019,1,1, 365)   ! 2019 only
     call tmadapter_init(20190101, 0, 20200101, 0, 3600, .false.)
     call efc_check_coverage()                  ! must pass (final day 2019-12-31)
     call pass('midnight_stop')

  case ('nonmidnight_stop')
     ! aligned non-midnight stop: stop 2019-12-31 23:00 with dt=3600 => final
     ! interval begins 2019-12-31 22:00, i.e. the 2019-12-31 record IS required.
     call setup_forcing_window(2019,1,1, 365)
     call tmadapter_init(20190101, 0, 20191231, 82800, 3600, .false.)   ! 23:00:00 stop
     call efc_check_coverage()                  ! requires 2019-12-31 (present) -> pass
     call pass('nonmidnight_stop')

  case ('two_timesteps')
     ! The clock-derived timestamp must RESPOND to the configured timestep.
     ! After exactly one advance from the same start, the current-time tod equals
     ! the timestep length; two different dt values must give two different
     ! current times. We assert this explicitly (not merely non-crash), using the
     ! same adapter clock the production helper reads.
     call setup_forcing_window(2019,1,1, 365)
     ! hourly: after 1 advance, curr = 2019-01-01 01:00 (tod=3600)
     call tmadapter_init(20190101, 0, 20190103, 0, 3600, .false.)
     call tmadapter_advance()
     call get_curr_date(py,pm,pd,ptod)
     if (ptod /= 3600) call fail('two_timesteps: hourly curr tod should be 3600')
     ! 6-hourly: after 1 advance, curr = 2019-01-01 06:00 (tod=21600)
     call tmadapter_init(20190101, 0, 20190103, 0, 21600, .false.)
     call tmadapter_advance()
     call get_curr_date(sy,sm,sd,stod)
     if (stod /= 21600) call fail('two_timesteps: 6-hourly curr tod should be 21600')
     if (ptod == stod) call fail('two_timesteps: timestamps did not respond to dt')
     ! and the daily forcing record is correctly the start day for both (same day)
     call efc_forcing_date(y,m,d)
     call expect_date('two_timesteps rec-day', y,m,d, 2019,1,1)
     call pass('two_timesteps')

  case ('nonmidnight_stop_uncovered')
     ! Non-midnight stop whose FINAL interval begins on an UNCOVERED day.
     ! Forcing covers only 2019 (ends 2019-12-31). Stop = 2020-01-01 01:00,
     ! dt = 1 h => final interval begins 2020-01-01 00:00, requiring the
     ! 2020-01-01 record, which is ABSENT. Coverage must FAIL for that reason.
     call setup_forcing_window(2019,1,1, 365)             ! 2019 only
     call tmadapter_init(20190101, 0, 20200101, 3600, 3600, .false.)  ! stop 2020-01-01 01:00
     call efc_check_coverage()                            ! must abort (missing 2020-01-01)
     call fail('nonmidnight_stop_uncovered: should have aborted for missing Jan-1 record')

  case ('uncovered_begin')
     ! segment begins 2018-12-01, before the forcing (2019-01-01..)
     call setup_forcing()
     call tmadapter_init(20181201, 0, 20190401, 0, 3600, .false.)
     call efc_check_coverage()                  ! must abort for coverage reason
     call fail('uncovered_begin: should have aborted')

  case ('uncovered_end')
     ! stop 2025-06-01 needs 2025 records beyond coverage (ends 2024-12-31)
     call setup_forcing()
     call tmadapter_init(20240101, 0, 20250601, 0, 3600, .false.)
     call efc_check_coverage()
     call fail('uncovered_end: should have aborted')

  case ('forbidden_defaults')
     ! prove the adapter (mirroring the pinned restriction) aborts if
     ! get_timemgr_defaults is called after init. The production coverage path
     ! must NOT call it; here we call it directly to confirm the misuse is caught.
     call setup_forcing()
     call tmadapter_init(20190101, 0, 20200101, 0, 3600, .false.)
     call call_forbidden_defaults()             ! expect error stop 7
     call fail('forbidden_defaults: adapter should have aborted')

  case ('off_no_clock')
     ! EFC OFF: efc_check_coverage must return immediately without touching the
     ! clock. We deliberately do NOT initialize the adapter clock; if coverage
     ! inspected it, the adapter would error. use_efc_lignin stays .false.
     use_efc_lignin = .false.
     call efc_check_coverage()                  ! no-op; must not touch clock
     call pass('off_no_clock')

  case default
     call fail('unknown case '//trim(cse))
  end select

contains

  subroutine setup_forcing()
    call setup_forcing_window(2019,1,1, 2190)   ! 2019-01-01 .. 2024-12-31
  end subroutine setup_forcing

  subroutine setup_forcing_window(y0, m0, d0, ndays)
    integer, intent(in) :: y0, m0, d0, ndays
    integer :: i, yy, mm, dd
    use_efc_lignin = .true.
    efc_ndays = ndays
    efc_nlev  = 10
    efc_day0  = efc_abs_noleap_day(y0, m0, d0)
    if (allocated(efc_date_keys)) deallocate(efc_date_keys)
    allocate(efc_date_keys(ndays))
    do i = 1, ndays
       call abs_to_date(efc_day0 + (i-1), yy, mm, dd)
       efc_date_keys(i) = efc_date_key(yy, mm, dd)
    end do
  end subroutine setup_forcing_window

  subroutine abs_to_date(ad, yy, mm, dd)
    ! local no-leap decode mirroring the module (epoch yr 0)
    integer, intent(in) :: ad
    integer, intent(out) :: yy, mm, dd
    integer, parameter :: C(12) = (/0,31,59,90,120,151,181,212,243,273,304,334/)
    integer :: rem, k
    yy = floor(real(ad,kind(1.0d0))/365.0d0)
    rem = ad - yy*365
    mm = 1; dd = 1
    do k = 12, 1, -1
       if (rem >= C(k)) then
          mm = k; dd = rem - C(k) + 1; exit
       end if
    end do
  end subroutine abs_to_date

  subroutine advance_to_prevdate(target_ymd)
    integer, intent(in) :: target_ymd
    integer :: i, a, b, c, t, key
    do i = 1, 100000
       call get_prev_date(a, b, c, t)
       key = a*10000 + b*100 + c
       if (key == target_ymd) return
       call tmadapter_advance()
    end do
    call fail('advance_to_prevdate: target not reached')
  end subroutine advance_to_prevdate

  subroutine call_forbidden_defaults()
    use elm_time_manager, only : get_timemgr_defaults
    integer :: s
    call get_timemgr_defaults(stop_ymd_out=s)
  end subroutine call_forbidden_defaults

  subroutine expect_date(tag, ay,am,ad, wy,wm,wd)
    character(len=*), intent(in) :: tag
    integer, intent(in) :: ay,am,ad,wy,wm,wd
    if (.not. (ay==wy .and. am==wm .and. ad==wd)) then
       write(0,*) 'DATE MISMATCH ['//trim(tag)//'] got', ay,am,ad, ' want', wy,wm,wd
       call fail('expect_date '//trim(tag))
    end if
  end subroutine expect_date

  subroutine pass(name)
    character(len=*), intent(in) :: name
    write(*,'(a)') 'PASS '//trim(name)
    stop 0
  end subroutine pass

  subroutine fail(name)
    character(len=*), intent(in) :: name
    write(0,'(a)') 'FAIL '//trim(name)
    error stop 1
  end subroutine fail

end program efc_clock_conformity
