module EfcLigninForcingMod

  !-----------------------------------------------------------------------------
  ! EFC lignin-scalar forcing (campaign SourceMod).
  !
  ! Prescribes a daily, per-active-layer EFC-lignin relative-abundance scalar
  ! (Option A) that replaces the t_scalar*w_scalar environmental multiplier
  ! when enabled. This SourceMods profile (control-efc-l3s3) applies that
  ! scalar to both the lignin litter pool (i_litr3) and the soil-3 pool
  ! (i_soil3). The reader, namelist, and forcing file are unchanged from
  ! the accepted LITR3-only profile; only the rate-assignment sites differ.
  !
  ! Design (see log/04a_efc_source_design.md, log/04b_efc_correction.md,
  ! log/04b_time_site_correction.md; plan Implementation_Plan.md v0.5 §2.2-2.5):
  !   * Disabled by default (standalone efc_lignin.nml; missing file => OFF, no
  !     NetCDF access).
  !   * ON: load the validated Option A forcing ONCE at host initialization.
  !     Time decoding is GENERAL: any nonempty, contiguous, strictly increasing
  !     daily no-leap series with a midnight reference origin and whole-day
  !     offsets is accepted (arbitrary start/end, partial years, nonzero or
  !     negative whole-day first offset). There are NO fixed-year, fixed-record,
  !     January-1-origin, zero-first-offset, or fixed-10-layer requirements.
  !     The ORIGINAL time coordinate is read as real(r8) and validated (finite,
  !     whole-day, contiguous, no Feb 29) BEFORE integer conversion. Dimension
  !     identity/order and the levdcmp coordinate (values 1..N in order) are
  !     checked. The file layer count must equal the initialized model
  !     nlevdecomp. Scalar values are copied exactly (no renorm/interpolation).
  !   * Record mapping uses an ABSOLUTE no-leap day index, so any valid origin
  !     and first-offset decode consistently. A YYYYMMDD date-key per record is
  !     retained; runtime selection requires an EXACT date match.
  !   * Option 2 coverage: at initialization the forcing must CONTAIN every day
  !     of the current model execution segment (from the initialized ELM clock);
  !     extra records before/after are allowed, and continuation runs need only
  !     their own segment covered. No equal-length requirement, no manual
  !     start/end namelist, no clamping/wrapping.
  !   * Timestep->record mapping is resolved and validated ON THE HOST before
  !     decomp_rate_constants_cn, using the BEGINNING-of-interval model date; the
  !     validated 1-based record is passed into the decomposition routine as a
  !     local argument (no shared mutable state, no in-routine I/O/sentinel).
  !
  ! Scope note (owner decision): this product has no _FillValue/missing_value;
  ! missing-value metadata handling is intentionally NOT implemented. Finite and
  ! [0,1] range validation are retained.
  !-----------------------------------------------------------------------------

  use shr_kind_mod , only : r8 => shr_kind_r8
  use abortutils   , only : endrun
  use shr_log_mod  , only : errMsg => shr_log_errMsg

  implicit none
  private
  save

  ! ---- public API ----------------------------------------------------------
  public :: efc_lignin_init            ! host init: read config + forcing (once)
  public :: efc_check_coverage         ! host: require forcing contains the exec segment
  public :: efc_forcing_date           ! host: beginning-of-interval date (shared init+runtime)
  public :: efc_prepare_record         ! host: resolve+validate record for a model date
  public :: efc_record_index           ! map (yr,mon,day) -> 1-based record (arithmetic candidate)
  public :: efc_date_key               ! (yr,mon,day) -> YYYYMMDD integer key
  public :: efc_abs_noleap_day         ! (yr,mon,day) -> absolute no-leap day index (epoch yr 0)

  ! ---- public configuration / state ----------------------------------------
  logical , public :: use_efc_lignin = .false.      ! master switch (default OFF)
  character(len=256), public :: efc_lignin_file = ' '
  integer , public :: efc_nlev  = 0                 ! active decomp layers (= nlevdecomp)
  integer , public :: efc_ndays = 0                 ! number of daily records (dynamic)
  integer , public :: efc_day0  = 0                 ! absolute no-leap day index of record 1

  ! Scalar values: (layer, day). Layer-major so the per-day column is
  ! contiguous for the decomposition loop over j=1:nlevdecomp.
  real(r8), allocatable, public :: efc_lignin_scalar(:,:)
  ! Integer YYYYMMDD date key for each record (1:efc_ndays).
  integer , allocatable, public :: efc_date_keys(:)

  logical, public :: efc_initialized = .false.      ! once-only guard

  integer, parameter :: EFC_DAYS_PER_YEAR = 365     ! no-leap
  integer, parameter, dimension(12) :: EFC_CUMDAYS = &
       (/ 0,31,59,90,120,151,181,212,243,273,304,334 /) ! cumulative no-leap doy base
  integer, parameter, dimension(12) :: EFC_MONLEN = &
       (/ 31,28,31,30,31,30,31,31,30,31,30,31 /)         ! no-leap month lengths

  !$acc declare create(use_efc_lignin, efc_nlev, efc_ndays, efc_day0, &
  !$acc                 efc_lignin_scalar, efc_date_keys)

contains

  !---------------------------------------------------------------------------
  pure function efc_date_key(yr, mon, day) result(key)
    !$acc routine seq
    integer, intent(in) :: yr, mon, day
    integer :: key
    key = yr*10000 + mon*100 + day
  end function efc_date_key

  !---------------------------------------------------------------------------
  pure function efc_valid_noleap_date(yr, mon, day) result(ok)
    ! True iff (yr,mon,day) is a valid no-leap calendar date: month 1..12 and
    ! day within the no-leap month length (rejects Feb 29, Apr 31, etc.).
    !$acc routine seq
    integer, intent(in) :: yr, mon, day
    logical :: ok
    ok = .false.
    if (mon < 1 .or. mon > 12) return
    if (day < 1 .or. day > EFC_MONLEN(mon)) return
    ok = .true.
  end function efc_valid_noleap_date

  !---------------------------------------------------------------------------
  pure function efc_abs_noleap_day(yr, mon, day) result(ad)
    ! Absolute no-leap day index relative to a fixed epoch (year 0, Jan 1 = 0).
    ! 365 days/year, fixed month lengths, no Feb 29. Valid for any year, and
    ! consistent for any origin and (nonzero/negative) first offset.
    !$acc routine seq
    integer, intent(in) :: yr, mon, day
    integer :: ad
    if (mon < 1 .or. mon > 12 .or. day < 1 .or. day > 31) then
       ad = -huge(1)            ! sentinel for invalid date (caller bounds-checks)
       return
    end if
    ad = yr*EFC_DAYS_PER_YEAR + EFC_CUMDAYS(mon) + (day - 1)
  end function efc_abs_noleap_day

  !---------------------------------------------------------------------------
  pure function efc_record_index(yr, mon, day) result(rec)
    ! 1-based arithmetic candidate record for a no-leap date, using the stored
    ! absolute day index of record 1 (efc_day0). The caller MUST still confirm
    ! efc_date_keys(rec) equals the requested date (exact match).
    !$acc routine seq
    integer, intent(in) :: yr, mon, day
    integer :: rec, ad
    ad = efc_abs_noleap_day(yr, mon, day)
    if (ad == -huge(1)) then
       rec = -1
       return
    end if
    rec = ad - efc_day0 + 1
  end function efc_record_index

  !---------------------------------------------------------------------------
  subroutine efc_prepare_record(yr, mon, day, rec)
    ! HOST-side. Given a model date (yr,mon,day) -- the BEGINNING-of-interval
    ! date for the current timestep -- resolve and validate the 1-based forcing
    ! record. The decoded NetCDF date coordinate is authoritative: the candidate
    ! index is confirmed against efc_date_keys(rec). Aborts (endrun) if EFC is ON
    ! and the date is out of range or does not match -- no clamping, no wrapping.
    ! When EFC is OFF, returns rec=0 (unused by the OFF rate expression).
    integer, intent(in)  :: yr, mon, day
    integer, intent(out) :: rec
    character(len=*), parameter :: subname = 'efc_prepare_record'
    integer :: key

    rec = 0
    if (.not. use_efc_lignin) return

    rec = efc_record_index(yr, mon, day)
    key = efc_date_key(yr, mon, day)
    if (rec < 1 .or. rec > efc_ndays) then
       write(*,*) subname//' ERROR: EFC forcing requested for model date YYYYMMDD=', key, &
                  ' (record candidate ', rec, ') outside file coverage [', &
                  efc_date_keys(1), '..', efc_date_keys(efc_ndays), ']. No clamping.'
       call endrun(msg=subname//' ERROR: EFC model date outside forcing coverage'//errMsg(__FILE__,__LINE__))
    end if
    if (efc_date_keys(rec) /= key) then
       write(*,*) subname//' ERROR: EFC date mismatch. model YYYYMMDD=', key, &
                  ' but forcing record ', rec, ' holds date ', efc_date_keys(rec)
       call endrun(msg=subname//' ERROR: EFC forcing date does not match model date'//errMsg(__FILE__,__LINE__))
    end if
  end subroutine efc_prepare_record

  !---------------------------------------------------------------------------
  subroutine efc_forcing_date(yr, mon, day)
    ! HOST-side shared helper: the calendar date of the BEGINNING of the current
    ! physical interval, used BOTH for the initialization coverage-begin and for
    ! runtime per-step record selection, so the two interpretations are
    ! identical. Handles initial-step-zero explicitly (the underlying prevTime
    ! lies one timestep before startup; we select the startup date instead) and
    ! the restart advance (timemgr_restart advances the clock once before
    ! initialization returns, so get_prev_date already yields the correct resumed
    ! interval start). Record selection stays date-based (no step counter).
    use elm_time_manager, only : is_first_step, get_start_date, get_prev_date
    integer, intent(out) :: yr, mon, day
    integer :: tod
    if (is_first_step()) then
       ! nstep == 0: initial run, first interval begins at the start date.
       call get_start_date(yr, mon, day, tod)
    else
       ! ordinary step, or first/continuing restart step (post-advance):
       ! prevTime is the beginning of the interval being integrated.
       call get_prev_date(yr, mon, day, tod)
    end if
  end subroutine efc_forcing_date

  !---------------------------------------------------------------------------
  subroutine efc_check_coverage()
    ! HOST-side, Option 2 coverage containment. Reads the initialized ELM clock
    ! (READ-ONLY) and requires the forcing to contain every daily record of the
    ! CURRENT execution segment. Extra records before/after are allowed; a
    ! continuation segment need only cover itself. No-op when EFC is OFF. Must be
    ! called at init AFTER efc_lignin_init and after the time manager is
    ! initialized.
    !
    ! IMPORTANT: get_timemgr_defaults ABORTS once the time manager is initialized
    ! (it is a startup-defaults accessor), so the stop timestamp and timestep are
    ! read from the ACTUAL initialized clock via get_clock into a temporary
    ! ESMF_Clock (never advancing/altering the live clock). The final required
    ! day is the BEGINNING of the final physical interval = (stopTime - timeStep),
    ! which is correct for both midnight and non-midnight stops and for runs whose
    ! stop was computed from an elapsed duration. No fixed day/hour is subtracted.
    use elm_time_manager, only : get_calendar, NO_LEAP_C, get_clock
    use ESMF   ! full import so ESMF_Time - ESMF_TimeInterval operator is in scope
    character(len=*), parameter :: subname = 'efc_check_coverage'
    integer :: by, bm, bd                ! execution-segment begin date
    integer :: fy, fm, fd, ftod          ! final-interval-begin date
    integer :: rec_begin, rec_end, rc
    character(len=32) :: cal
    type(ESMF_Clock)        :: tmpclock
    type(ESMF_Time)         :: stop_time, final_begin, seed_t
    type(ESMF_TimeInterval) :: dt_int, seed_dt

    if (.not. use_efc_lignin) return     ! OFF: do not inspect clock or forcing

    ! model calendar must be no-leap to match the forcing convention
    cal = get_calendar()
    if (trim(adjustl(cal)) /= trim(NO_LEAP_C)) then
       write(*,*) subname//' ERROR: model calendar="'//trim(cal)// &
                  '" but EFC forcing requires NO_LEAP'
       call endrun(msg=subname//' ERROR: model calendar is not NO_LEAP'//errMsg(__FILE__,__LINE__))
    end if

    ! segment begin: shared interpretation (startup date at nstep==0, else prev)
    call efc_forcing_date(by, bm, bd)

    ! segment end: read the ACTUAL initialized clock (read-only) via a temporary
    ! clock object. get_clock copies timeStep/start/stop/ref onto the supplied
    ! clock; we then read stopTime and timeStep and compute the final-interval
    ! begin = stopTime - timeStep. The temporary clock is destroyed afterwards;
    ! the live clock is never advanced or modified.
    ! Create the temporary clock with valid seed times (ESMF_ClockCreate requires
    ! timeStep/startTime/stopTime); get_clock then OVERWRITES these with the live
    ! clock's actual timeStep/start/stop/ref. The live clock is never modified.
    call ESMF_TimeSet(seed_t, yy=2000, mm=1, dd=1, s=0, rc=rc)
    if (rc /= ESMF_SUCCESS) &
         call endrun(msg=subname//' ERROR: seed time set failed'//errMsg(__FILE__,__LINE__))
    call ESMF_TimeIntervalSet(seed_dt, s=1, rc=rc)
    if (rc /= ESMF_SUCCESS) &
         call endrun(msg=subname//' ERROR: seed interval set failed'//errMsg(__FILE__,__LINE__))
    tmpclock = ESMF_ClockCreate(timeStep=seed_dt, startTime=seed_t, &
                                stopTime=seed_t+seed_dt, name='efc_tmp_clock', rc=rc)
    if (rc /= ESMF_SUCCESS) &
         call endrun(msg=subname//' ERROR: could not create temporary ESMF clock'//errMsg(__FILE__,__LINE__))
    call get_clock(tmpclock)                       ! copies bounds + timeStep (not currTime)
    call ESMF_ClockGet(tmpclock, stopTime=stop_time, timeStep=dt_int, rc=rc)
    if (rc /= ESMF_SUCCESS) &
         call endrun(msg=subname//' ERROR: could not read stop/timestep from clock'//errMsg(__FILE__,__LINE__))
    final_begin = stop_time - dt_int               ! beginning of the final interval
    call ESMF_TimeGet(final_begin, yy=fy, mm=fm, dd=fd, s=ftod, rc=rc)
    if (rc /= ESMF_SUCCESS) &
         call endrun(msg=subname//' ERROR: could not decode final-interval date'//errMsg(__FILE__,__LINE__))
    call ESMF_ClockDestroy(tmpclock, rc=rc)        ! release temporary resources

    rec_begin = efc_abs_noleap_day(by, bm, bd) - efc_day0 + 1
    rec_end   = efc_abs_noleap_day(fy, fm, fd) - efc_day0 + 1

    ! Reversed bounds are an explicit diagnostic (not silently repaired).
    if (rec_end < rec_begin) then
       write(*,*) subname//' ERROR: reversed execution-segment bounds. begin=', &
                  efc_date_key(by,bm,bd), ' final-interval-begin=', efc_date_key(fy,fm,fd), &
                  ' (stop before start?). No silent repair.'
       call endrun(msg=subname//' ERROR: reversed EFC execution-segment bounds'//errMsg(__FILE__,__LINE__))
    end if

    if (rec_begin < 1 .or. rec_end > efc_ndays) then
       write(*,*) subname//' ERROR: EFC forcing does not contain the execution segment.'
       write(*,*) '   segment begin=', efc_date_key(by,bm,bd), &
                  ' final-interval-begin=', efc_date_key(fy,fm,fd)
       write(*,*) '   forcing coverage=[', efc_date_keys(1), '..', efc_date_keys(efc_ndays), &
                  '] records=', efc_ndays
       call endrun(msg=subname//' ERROR: EFC forcing coverage does not contain execution segment'//errMsg(__FILE__,__LINE__))
    end if

    write(*,*) subname//': EFC coverage OK. segment [', efc_date_key(by,bm,bd), &
               '..', efc_date_key(fy,fm,fd), '] contained in forcing [', &
               efc_date_keys(1), '..', efc_date_keys(efc_ndays), '].'
  end subroutine efc_check_coverage

  !---------------------------------------------------------------------------
  subroutine efc_lignin_init(nlevdecomp_active)
    ! Host-side, once-only. Reads efc_lignin.nml; if OFF, returns without any
    ! NetCDF access. If ON, loads and validates the forcing + time coordinate.
    use netcdf
    integer, intent(in) :: nlevdecomp_active   ! = nlevdecomp (active layers)

    character(len=*), parameter :: nmlfile = 'efc_lignin.nml'
    character(len=*), parameter :: subname = 'efc_lignin_init'
    logical :: exists
    integer :: nu, ios
    integer :: ncid, did_time, did_lev, vid_scal, vid_time, vid_lev
    integer :: nt, nlev, i, j, ndims, cndims, off_i, off0
    integer :: sdimids(2), tdimids(1), ldimids(1)
    real(r8), allocatable :: trealv(:), lrealv(:)
    real(r8), allocatable :: raw2d(:,:)
    character(len=256) :: tunits, tcal
    integer :: base_yr, base_mon, base_day, base_tod, base_absday
    integer :: yr, mon, day, prevkey
    real(r8) :: vmin, vmax, off_r

    namelist /efc_lignin_inparm/ use_efc_lignin, efc_lignin_file

    if (efc_initialized) return          ! once-only guard
    efc_initialized = .true.

    use_efc_lignin  = .false.            ! defaults
    efc_lignin_file = ' '

    ! --- read standalone namelist if present; absent => OFF ------------------
    inquire(file=trim(nmlfile), exist=exists)
    if (exists) then
       open(newunit=nu, file=trim(nmlfile), status='old', action='read', iostat=ios)
       if (ios /= 0) call endrun(msg=subname//' ERROR: cannot open '//trim(nmlfile)//errMsg(__FILE__,__LINE__))
       read(nu, nml=efc_lignin_inparm, iostat=ios)
       close(nu)
       if (ios /= 0) call endrun(msg=subname//' ERROR: cannot parse '//trim(nmlfile)//errMsg(__FILE__,__LINE__))
    end if

    if (.not. use_efc_lignin) then
       write(*,*) subname//': EFC lignin forcing DISABLED (default).'
       !$acc update device(use_efc_lignin)
       return                            ! OFF: no NetCDF access
    end if

    if (len_trim(efc_lignin_file) == 0) &
         call endrun(msg=subname//' ERROR: use_efc_lignin=.true. but efc_lignin_file is empty'//errMsg(__FILE__,__LINE__))
    inquire(file=trim(efc_lignin_file), exist=exists)
    if (.not. exists) &
         call endrun(msg=subname//' ERROR: efc_lignin_file not found: '//trim(efc_lignin_file)//errMsg(__FILE__,__LINE__))

    ! --- open + inquire dimensions ------------------------------------------
    call efc_nc(nf90_open(trim(efc_lignin_file), nf90_nowrite, ncid), subname, 'open')
    call efc_nc(nf90_inq_dimid(ncid, 'time',    did_time), subname, 'inq time dim')
    call efc_nc(nf90_inq_dimid(ncid, 'levdcmp', did_lev),  subname, 'inq levdcmp dim')
    call efc_nc(nf90_inquire_dimension(ncid, did_time, len=nt),  subname, 'len time')
    call efc_nc(nf90_inquire_dimension(ncid, did_lev,  len=nlev), subname, 'len levdcmp')

    ! Layer count must equal the initialized model nlevdecomp (no fixed literal).
    if (nlev /= nlevdecomp_active) then
       write(*,*) subname//' ERROR: levdcmp=', nlev, ' /= active nlevdecomp=', nlevdecomp_active
       call endrun(msg=subname//' ERROR: EFC layer count mismatch with model nlevdecomp'//errMsg(__FILE__,__LINE__))
    end if
    ! Nonempty daily series (record count is dynamic).
    if (nt < 1) call endrun(msg=subname//' ERROR: EFC time dimension is empty'//errMsg(__FILE__,__LINE__))
    efc_nlev  = nlev
    efc_ndays = nt

    ! --- schema: scalar rank + dimension identity and ORDER -----------------
    ! On disk efc_lignin_scalar(time, levdcmp); the Fortran netCDF library
    ! returns dimids fastest-first, so dimids = (levdcmp, time). Verify exactly.
    call efc_nc(nf90_inq_varid(ncid, 'efc_lignin_scalar', vid_scal), subname, 'inq scalar var')
    call efc_nc(nf90_inquire_variable(ncid, vid_scal, ndims=ndims), subname, 'scalar ndims')
    if (ndims /= 2) call endrun(msg=subname//' ERROR: efc_lignin_scalar is not rank-2'//errMsg(__FILE__,__LINE__))
    call efc_nc(nf90_inquire_variable(ncid, vid_scal, dimids=sdimids), subname, 'scalar dimids')
    if (sdimids(1) /= did_lev .or. sdimids(2) /= did_time) then
       write(*,*) subname//' ERROR: efc_lignin_scalar Fortran dim order must be (levdcmp,time); got dimids', sdimids
       call endrun(msg=subname//' ERROR: EFC scalar dimension order unexpected'//errMsg(__FILE__,__LINE__))
    end if

    ! time must be a 1-D coordinate on the time dimension
    call efc_nc(nf90_inq_varid(ncid, 'time', vid_time), subname, 'inq time var')
    call efc_nc(nf90_inquire_variable(ncid, vid_time, ndims=cndims), subname, 'time ndims')
    if (cndims /= 1) call endrun(msg=subname//' ERROR: time is not a 1-D coordinate'//errMsg(__FILE__,__LINE__))
    call efc_nc(nf90_inquire_variable(ncid, vid_time, dimids=tdimids), subname, 'time dimids')
    if (tdimids(1) /= did_time) call endrun(msg=subname//' ERROR: time coordinate not on time dim'//errMsg(__FILE__,__LINE__))

    ! levdcmp must be a 1-D coordinate on the layer dimension
    call efc_nc(nf90_inq_varid(ncid, 'levdcmp', vid_lev), subname, 'inq levdcmp var')
    call efc_nc(nf90_inquire_variable(ncid, vid_lev, ndims=cndims), subname, 'levdcmp ndims')
    if (cndims /= 1) call endrun(msg=subname//' ERROR: levdcmp is not a 1-D coordinate'//errMsg(__FILE__,__LINE__))
    call efc_nc(nf90_inquire_variable(ncid, vid_lev, dimids=ldimids), subname, 'levdcmp dimids')
    if (ldimids(1) /= did_lev) call endrun(msg=subname//' ERROR: levdcmp coordinate not on layer dim'//errMsg(__FILE__,__LINE__))

    ! --- read scalar as (levdcmp, time) [verified order above] --------------
    allocate(raw2d(nlev, nt))
    call efc_nc(nf90_get_var(ncid, vid_scal, raw2d), subname, 'get scalar')

    ! --- layer coordinate: read as real, validate integral 1..N in order ----
    allocate(lrealv(nlev))
    call efc_nc(nf90_get_var(ncid, vid_lev, lrealv), subname, 'get levdcmp')
    do j = 1, nlev
       if (lrealv(j) /= lrealv(j) .or. abs(lrealv(j)) > huge(1.0_r8)) &
            call endrun(msg=subname//' ERROR: non-finite levdcmp coordinate'//errMsg(__FILE__,__LINE__))
       if (abs(lrealv(j) - real(j,r8)) > 1.0e-9_r8) then
          write(*,*) subname//' ERROR: levdcmp(',j,')=',lrealv(j),' expected ',j,' (reversed/permuted/fractional)'
          call endrun(msg=subname//' ERROR: levdcmp coordinate must be 1..N in order'//errMsg(__FILE__,__LINE__))
       end if
    end do
    deallocate(lrealv)

    ! --- read + validate time attributes ------------------------------------
    tunits = ' '; tcal = ' '
    call efc_nc(nf90_get_att(ncid, vid_time, 'units',    tunits), subname, 'get time:units')
    call efc_nc(nf90_get_att(ncid, vid_time, 'calendar', tcal),   subname, 'get time:calendar')

    if (trim(adjustl(tcal)) /= 'noleap' .and. trim(adjustl(tcal)) /= '365_day') then
       write(*,*) subname//' ERROR: unsupported calendar="'//trim(tcal)//'"'
       call endrun(msg=subname//' ERROR: EFC calendar must be noleap/365_day'//errMsg(__FILE__,__LINE__))
    end if
    ! strict "days since YYYY-MM-DD[ HH:MM:SS]" with a MIDNIGHT reference origin.
    ! The origin may be ANY valid calendar date (not restricted to January 1).
    call efc_parse_days_since(tunits, base_yr, base_mon, base_day, base_tod, subname)
    if (.not. efc_valid_noleap_date(base_yr, base_mon, base_day)) then
       write(*,*) subname//' ERROR: EFC time origin ', efc_date_key(base_yr,base_mon,base_day), &
                  ' is not a valid no-leap date (bad month, or day beyond month length / Feb 29)'
       call endrun(msg=subname//' ERROR: EFC time origin is not a valid no-leap date'//errMsg(__FILE__,__LINE__))
    end if
    if (base_tod /= 0) &
         call endrun(msg=subname//' ERROR: EFC time reference must be midnight (00:00:00)'//errMsg(__FILE__,__LINE__))
    base_absday = efc_abs_noleap_day(base_yr, base_mon, base_day)

    ! --- read time coordinate as REAL; validate BEFORE integer conversion ---
    allocate(trealv(nt))
    call efc_nc(nf90_get_var(ncid, vid_time, trealv), subname, 'get time (real)')
    call efc_nc(nf90_close(ncid), subname, 'close')

    allocate(efc_date_keys(nt))
    prevkey = -1
    off0    = 0
    do i = 1, nt
       off_r = trealv(i)
       ! finiteness
       if (off_r /= off_r .or. abs(off_r) > huge(1.0_r8)) &
            call endrun(msg=subname//' ERROR: non-finite time offset'//errMsg(__FILE__,__LINE__))
       ! whole-day integrality (reject fractional / sub-daily shifts) BEFORE int
       if (abs(off_r - anint(off_r)) > 1.0e-6_r8) then
          write(*,*) subname//' ERROR: fractional time offset[',i,']=',off_r,' (not a whole day)'
          call endrun(msg=subname//' ERROR: EFC time offsets must be whole days'//errMsg(__FILE__,__LINE__))
       end if
       off_i = nint(off_r)
       if (i == 1) off0 = off_i
       ! contiguous daily: offset(i) == offset(1) + (i-1). The first offset may be
       ! any whole number (nonzero or negative). This catches gaps, duplicates,
       ! reordering, and non-unit steps while allowing an arbitrary origin.
       if (off_i /= off0 + (i-1)) then
          write(*,*) subname//' ERROR: time offset[',i,']=',off_i,' expected ',off0+(i-1), &
                     ' (non-contiguous/duplicate/reordered)'
          call endrun(msg=subname//' ERROR: EFC time offsets not contiguous daily from first'//errMsg(__FILE__,__LINE__))
       end if
       ! decode absolute no-leap date from origin + offset
       call efc_absday_to_date(base_absday + off_i, yr, mon, day)
       if (mon == 2 .and. day == 29) &
          call endrun(msg=subname//' ERROR: EFC contains Feb 29 (not no-leap)'//errMsg(__FILE__,__LINE__))
       efc_date_keys(i) = efc_date_key(yr, mon, day)
       if (efc_date_keys(i) <= prevkey) &
          call endrun(msg=subname//' ERROR: EFC dates not strictly increasing/unique'//errMsg(__FILE__,__LINE__))
       prevkey = efc_date_keys(i)
    end do
    deallocate(trealv)

    ! absolute no-leap day index of record 1 (origin abs-day + first offset)
    efc_day0 = base_absday + off0

    ! --- finiteness + [0,1] range; exact copy, no renormalization -----------
    allocate(efc_lignin_scalar(nlev, nt))
    vmin =  huge(1.0_r8); vmax = -huge(1.0_r8)
    do i = 1, nt
       do j = 1, nlev
          if (raw2d(j,i) /= raw2d(j,i) .or. abs(raw2d(j,i)) > huge(1.0_r8)) &   ! NaN/Inf
               call endrun(msg=subname//' ERROR: non-finite EFC scalar value'//errMsg(__FILE__,__LINE__))
          efc_lignin_scalar(j,i) = raw2d(j,i)     ! exact copy
          vmin = min(vmin, raw2d(j,i)); vmax = max(vmax, raw2d(j,i))
       end do
    end do
    if (vmin < 0.0_r8 .or. vmax > 1.0_r8) then
       write(*,*) subname//' ERROR: EFC scalar out of [0,1]: min=',vmin,' max=',vmax
       call endrun(msg=subname//' ERROR: EFC scalar out of range'//errMsg(__FILE__,__LINE__))
    end if
    deallocate(raw2d)

    write(*,*) subname//': EFC lignin forcing ENABLED. file=', trim(efc_lignin_file)
    write(*,*) subname//':   records=', efc_ndays, ' layers=', efc_nlev, &
               ' coverage=[', efc_date_keys(1), '..', efc_date_keys(nt), ']', &
               ' range=[',vmin,',',vmax,']'

    !$acc update device(use_efc_lignin, efc_nlev, efc_ndays, efc_day0)
    !$acc update device(efc_lignin_scalar, efc_date_keys)

  end subroutine efc_lignin_init

  !===========================================================================
  ! Helpers (host-side)
  !===========================================================================

  subroutine efc_nc(status, subname, what)
    use netcdf, only : nf90_noerr, nf90_strerror
    integer, intent(in) :: status
    character(len=*), intent(in) :: subname, what
    if (status /= nf90_noerr) then
       write(*,*) trim(subname)//' NetCDF ERROR ('//trim(what)//'): '//trim(nf90_strerror(status))
       call endrun(msg=trim(subname)//' NetCDF ERROR: '//trim(what)//errMsg(__FILE__,__LINE__))
    end if
  end subroutine efc_nc

  subroutine efc_parse_days_since(units, yr, mon, day, tod, subname)
    ! Strict parse of 'days since YYYY-MM-DD[ HH:MM:SS]'. Reject anything whose
    ! full meaning is not understood: wrong leading token, malformed date
    ! separators, non-numeric fields, or a nonzero/garbled time-of-day. The
    ! reference DATE may be any valid calendar date (origin not restricted).
    character(len=*), intent(in)  :: units
    integer,          intent(out) :: yr, mon, day, tod
    character(len=*), intent(in)  :: subname
    character(len=256) :: s, rest
    integer :: p, ios, hh, mm, ss, lr
    s = adjustl(units)
    p = index(s, 'days since')
    if (p /= 1) call endrun(msg=subname//' ERROR: time units must begin "days since ..."'//errMsg(__FILE__,__LINE__))
    s = adjustl(s(p+len('days since'):))
    ! date field: positions 1-4 year, 5 '-', 6-7 month, 8 '-', 9-10 day
    if (s(5:5) /= '-' .or. s(8:8) /= '-') &
         call endrun(msg=subname//' ERROR: malformed date separators in time units'//errMsg(__FILE__,__LINE__))
    read(s(1:4),  *, iostat=ios) yr ; if (ios/=0) call endrun(msg=subname//' ERROR: bad year in time units'//errMsg(__FILE__,__LINE__))
    read(s(6:7),  *, iostat=ios) mon; if (ios/=0) call endrun(msg=subname//' ERROR: bad month in time units'//errMsg(__FILE__,__LINE__))
    read(s(9:10), *, iostat=ios) day; if (ios/=0) call endrun(msg=subname//' ERROR: bad day in time units'//errMsg(__FILE__,__LINE__))
    ! optional time-of-day; default midnight. If present it must be EXACTLY
    ! "HH:MM:SS" (colon form) and equal to 00:00:00. Any trailing content after
    ! the seconds field (timezone, offset, 'UTC', 'Z', fractional, etc.) whose
    ! meaning we do not process is rejected -- not silently ignored.
    tod  = 0
    rest = adjustl(s(11:))
    lr   = len_trim(rest)
    if (lr > 0) then
       if (lr /= 8 .or. rest(3:3) /= ':' .or. rest(6:6) /= ':') &
          call endrun(msg=subname//' ERROR: time-of-day must be HH:MM:SS with no trailing text/timezone'//errMsg(__FILE__,__LINE__))
       hh = -1; mm = -1; ss = -1
       read(rest(1:2), *, iostat=ios) hh; if (ios/=0) call endrun(msg=subname//' ERROR: bad hour in time units'//errMsg(__FILE__,__LINE__))
       read(rest(4:5), *, iostat=ios) mm; if (ios/=0) call endrun(msg=subname//' ERROR: bad minute in time units'//errMsg(__FILE__,__LINE__))
       read(rest(7:8), *, iostat=ios) ss; if (ios/=0) call endrun(msg=subname//' ERROR: bad second in time units'//errMsg(__FILE__,__LINE__))
       if (hh /= 0 .or. mm /= 0 .or. ss /= 0) &
          call endrun(msg=subname//' ERROR: EFC time reference must be midnight'//errMsg(__FILE__,__LINE__))
       tod = hh*3600 + mm*60 + ss
    end if
  end subroutine efc_parse_days_since

  subroutine efc_absday_to_date(ad, yr, mon, day)
    ! Convert an absolute no-leap day index (epoch yr 0, Jan 1 = 0) to (y,m,d).
    integer, intent(in)  :: ad
    integer, intent(out) :: yr, mon, day
    integer :: rem, m
    ! floor division so negative absolute days (early origins) still decode.
    yr  = floor(real(ad,r8) / real(EFC_DAYS_PER_YEAR,r8))
    rem = ad - yr*EFC_DAYS_PER_YEAR            ! 0..364, 0-based day-of-year
    mon = 1; day = 1
    do m = 12, 1, -1
       if (rem >= EFC_CUMDAYS(m)) then
          mon = m
          day = rem - EFC_CUMDAYS(m) + 1
          exit
       end if
    end do
  end subroutine efc_absday_to_date

end module EfcLigninForcingMod
