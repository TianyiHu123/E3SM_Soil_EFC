module EfcLigninForcingMod

  !-----------------------------------------------------------------------------
  ! EFC lignin-scalar forcing (Phase 04B campaign SourceMod; 04B correction).
  !
  ! Prescribes a daily, per-active-layer EFC-lignin relative-abundance scalar
  ! (Option A) that replaces the t_scalar*w_scalar environmental multiplier for
  ! the lignin litter decomposition pool (i_litr3) in ELM, when enabled.
  !
  ! Design (see log/04a_efc_source_design.md, log/04b_efc_correction.md):
  !   * Disabled by default. Configuration via a standalone efc_lignin.nml.
  !     A missing namelist file means OFF (no NetCDF access).
  !   * ON: load the validated Option A forcing ONCE at host initialization
  !     (efc_lignin_init), using plain NetCDF. The ORIGINAL time coordinate is
  !     read as real(r8) and validated (finite, integral, contiguous daily
  !     offsets, midnight reference origin, noleap) BEFORE integer conversion.
  !     Dimension identity/order and the levdcmp coordinate (values 1..10) are
  !     checked. Scalar values are copied exactly (no renorm / no interpolation).
  !   * An integer YYYYMMDD date-key array is built from the validated time.
  !   * Timestep->record mapping is resolved and validated ON THE HOST, before
  !     decomp_rate_constants_cn, using the BEGINNING-of-interval model date
  !     (get_prev_date). The validated 1-based record is passed into the
  !     decomposition routine as a local argument (no shared mutable state, no
  !     in-routine I/O, no negative-rate sentinel). The exact date-key equality
  !     check is enforced on the host; it aborts before the rate calculation.
  !
  ! Memory: efc_lignin_scalar(nlev, ndays) with nlev=10, ndays=2190 (~170 KB).
  ! Single-site single-column initial target; generalizable to multi-column by
  ! adding a column dimension later (interface preserved).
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
  public :: efc_prepare_record         ! host: resolve+validate record for the current timestep
  public :: efc_record_index           ! map (yr,mon,day) -> 1-based record (arithmetic candidate)
  public :: efc_date_key               ! (yr,mon,day) -> YYYYMMDD integer key

  ! ---- public configuration / state ----------------------------------------
  logical , public :: use_efc_lignin = .false.      ! master switch (default OFF)
  character(len=256), public :: efc_lignin_file = ' '
  integer , public :: efc_nlev  = 0                 ! active decomp layers (=10)
  integer , public :: efc_ndays = 0                 ! records (=2190)
  integer , public :: efc_year0 = 0                 ! first forcing year (=2019)

  ! Scalar values: (layer, day). Layer-major so the per-day column is
  ! contiguous for the decomposition loop over j=1:nlevdecomp.
  real(r8), allocatable, public :: efc_lignin_scalar(:,:)
  ! Integer YYYYMMDD date key for each record (1:efc_ndays).
  integer , allocatable, public :: efc_date_keys(:)

  logical, public :: efc_initialized = .false.      ! once-only guard

  integer, parameter :: EFC_DAYS_PER_YEAR = 365     ! no-leap
  integer, parameter, dimension(12) :: EFC_CUMDAYS = &
       (/ 0,31,59,90,120,151,181,212,243,273,304,334 /) ! cumulative no-leap doy base

  !$acc declare create(use_efc_lignin, efc_nlev, efc_ndays, efc_year0, &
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
  pure function efc_record_index(yr, mon, day) result(rec)
    ! 1-based arithmetic candidate record for a no-leap date relative to
    ! efc_year0-01-01: rec = (yr-efc_year0)*365 + day_of_year(no-leap).
    ! Returns <=0 or >ndays for out-of-range dates. The caller MUST still
    ! confirm efc_date_keys(rec) equals the requested date (exact match).
    !$acc routine seq
    integer, intent(in) :: yr, mon, day
    integer :: rec, doy
    if (mon < 1 .or. mon > 12 .or. day < 1 .or. day > 31) then
       rec = -1
       return
    end if
    doy = EFC_CUMDAYS(mon) + day
    rec = (yr - efc_year0) * EFC_DAYS_PER_YEAR + doy
  end function efc_record_index

  !---------------------------------------------------------------------------
  subroutine efc_prepare_record(yr, mon, day, rec)
    ! HOST-side. Given the BEGINNING-of-interval model date (yr,mon,day) for the
    ! current timestep, resolve and validate the 1-based forcing record. The
    ! decoded NetCDF date coordinate is authoritative: the arithmetic candidate
    ! index is confirmed against efc_date_keys(rec). Aborts (endrun) if EFC is ON
    ! and the date is out of range or does not match -- no clamping, no sentinel.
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
                  ' (record candidate ', rec, ') outside validated coverage ', &
                  efc_year0*10000+101, '..', (efc_year0+5)*10000+1231, '. No clamping.'
       call endrun(msg=subname//' ERROR: EFC model date outside validated forcing coverage'//errMsg(__FILE__,__LINE__))
    end if
    if (efc_date_keys(rec) /= key) then
       write(*,*) subname//' ERROR: EFC date mismatch. model YYYYMMDD=', key, &
                  ' but forcing record ', rec, ' holds date ', efc_date_keys(rec)
       call endrun(msg=subname//' ERROR: EFC forcing date does not match model date'//errMsg(__FILE__,__LINE__))
    end if
  end subroutine efc_prepare_record

  !---------------------------------------------------------------------------
  subroutine efc_lignin_init(nlevdecomp_active)
    ! Host-side, once-only. Reads efc_lignin.nml; if OFF, returns without any
    ! NetCDF access. If ON, loads and validates the forcing + time coordinate.
    use netcdf
    integer, intent(in) :: nlevdecomp_active   ! = nlevdecomp (active layers, 10)

    character(len=*), parameter :: nmlfile = 'efc_lignin.nml'
    character(len=*), parameter :: subname = 'efc_lignin_init'
    logical :: exists
    integer :: nu, ios
    integer :: ncid, did_time, did_lev, vid_scal, vid_time, vid_lev
    integer :: nt, nlev, i, j, ndims, cndims, off_i
    integer :: sdimids(2), tdimids(1), ldimids(1)
    real(r8), allocatable :: trealv(:), lrealv(:)
    real(r8), allocatable :: raw2d(:,:)
    character(len=256) :: tunits, tcal
    integer :: base_yr, base_mon, base_day, base_tod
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

    if (nlev /= nlevdecomp_active) then
       write(*,*) subname//' ERROR: levdcmp=', nlev, ' /= active nlevdecomp=', nlevdecomp_active
       call endrun(msg=subname//' ERROR: EFC layer count mismatch'//errMsg(__FILE__,__LINE__))
    end if
    if (nlev /= 10) &
       call endrun(msg=subname//' ERROR: EFC must have 10 active layers'//errMsg(__FILE__,__LINE__))
    if (nt /= 6*EFC_DAYS_PER_YEAR) then   ! expect 2190 for 2019-2024 no-leap
       write(*,*) subname//' ERROR: time length=', nt, ' /= expected ', 6*EFC_DAYS_PER_YEAR
       call endrun(msg=subname//' ERROR: EFC record count mismatch'//errMsg(__FILE__,__LINE__))
    end if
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

    ! --- layer coordinate: read as real, validate integral 1..10 in order ---
    allocate(lrealv(nlev))
    call efc_nc(nf90_get_var(ncid, vid_lev, lrealv), subname, 'get levdcmp')
    do j = 1, nlev
       if (lrealv(j) /= lrealv(j) .or. abs(lrealv(j)) > huge(1.0_r8)) &
            call endrun(msg=subname//' ERROR: non-finite levdcmp coordinate'//errMsg(__FILE__,__LINE__))
       if (abs(lrealv(j) - real(j,r8)) > 1.0e-9_r8) then
          write(*,*) subname//' ERROR: levdcmp(',j,')=',lrealv(j),' expected ',j,' (reversed/permuted/fractional)'
          call endrun(msg=subname//' ERROR: levdcmp coordinate must be 1..10 in order'//errMsg(__FILE__,__LINE__))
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
    ! strict "days since YYYY-MM-DD[ HH:MM:SS]" with midnight reference origin
    call efc_parse_days_since(tunits, base_yr, base_mon, base_day, base_tod, subname)
    if (base_mon /= 1 .or. base_day /= 1) &
         call endrun(msg=subname//' ERROR: EFC time base must be YYYY-01-01'//errMsg(__FILE__,__LINE__))
    if (base_tod /= 0) &
         call endrun(msg=subname//' ERROR: EFC time reference must be midnight (00:00:00)'//errMsg(__FILE__,__LINE__))
    efc_year0 = base_yr

    ! --- read time coordinate as REAL; validate BEFORE integer conversion ---
    allocate(trealv(nt))
    call efc_nc(nf90_get_var(ncid, vid_time, trealv), subname, 'get time (real)')
    call efc_nc(nf90_close(ncid), subname, 'close')

    allocate(efc_date_keys(nt))
    prevkey = -1
    do i = 1, nt
       off_r = trealv(i)
       ! finiteness
       if (off_r /= off_r .or. abs(off_r) > huge(1.0_r8)) &
            call endrun(msg=subname//' ERROR: non-finite time offset'//errMsg(__FILE__,__LINE__))
       ! integral (reject fractional / non-midnight shifts) BEFORE int convert
       if (abs(off_r - anint(off_r)) > 1.0e-6_r8) then
          write(*,*) subname//' ERROR: fractional time offset[',i,']=',off_r,' (not a whole day)'
          call endrun(msg=subname//' ERROR: EFC time offsets must be whole days'//errMsg(__FILE__,__LINE__))
       end if
       off_i = nint(off_r)
       ! contiguous 0..N-1 (catches negatives, gaps, duplicates, shifts, reorder)
       if (off_i /= i-1) then
          write(*,*) subname//' ERROR: time offset[',i,']=',off_i,' expected ',i-1
          call endrun(msg=subname//' ERROR: EFC time offsets not contiguous 0..N-1'//errMsg(__FILE__,__LINE__))
       end if
       call efc_offset_to_date(off_i, base_yr, yr, mon, day)   ! no-leap decode
       if (mon == 2 .and. day == 29) &
          call endrun(msg=subname//' ERROR: EFC contains Feb 29 (not no-leap)'//errMsg(__FILE__,__LINE__))
       efc_date_keys(i) = efc_date_key(yr, mon, day)
       if (efc_date_keys(i) <= prevkey) &
          call endrun(msg=subname//' ERROR: EFC dates not strictly increasing/unique'//errMsg(__FILE__,__LINE__))
       prevkey = efc_date_keys(i)
    end do
    deallocate(trealv)

    ! coverage endpoints
    if (efc_date_keys(1)  /= efc_year0*10000 + 101) &
         call endrun(msg=subname//' ERROR: EFC does not start at YYYY-01-01'//errMsg(__FILE__,__LINE__))
    if (efc_date_keys(nt) /= (efc_year0+5)*10000 + 1231) &
         call endrun(msg=subname//' ERROR: EFC does not end at (YYYY+5)-12-31'//errMsg(__FILE__,__LINE__))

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
               ' years=', efc_year0, '..', efc_year0+5, ' range=[',vmin,',',vmax,']'

    !$acc update device(use_efc_lignin, efc_nlev, efc_ndays, efc_year0)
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
    ! separators, non-numeric fields, or a nonzero/garbled time-of-day.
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
    ! optional time-of-day; default midnight. Anything present must parse to 0.
    tod  = 0
    rest = adjustl(s(11:))
    lr   = len_trim(rest)
    if (lr > 0) then
       hh = -1; mm = -1; ss = -1
       read(rest, *, iostat=ios) hh, mm, ss
       if (ios /= 0) then
          ! try HH:MM:SS colon form
          if (len_trim(rest) >= 8 .and. rest(3:3) == ':' .and. rest(6:6) == ':') then
             read(rest(1:2), *, iostat=ios) hh
             read(rest(4:5), *, iostat=ios) mm
             read(rest(7:8), *, iostat=ios) ss
          end if
          if (ios /= 0) call endrun(msg=subname//' ERROR: unparseable time-of-day in time units'//errMsg(__FILE__,__LINE__))
       end if
       if (hh /= 0 .or. mm /= 0 .or. ss /= 0) &
          call endrun(msg=subname//' ERROR: EFC time reference must be midnight'//errMsg(__FILE__,__LINE__))
       tod = hh*3600 + mm*60 + ss
    end if
  end subroutine efc_parse_days_since

  subroutine efc_offset_to_date(off, base_yr, yr, mon, day)
    ! Convert a no-leap day offset (0-based) from base_yr-01-01 to (yr,mon,day).
    integer, intent(in)  :: off, base_yr
    integer, intent(out) :: yr, mon, day
    integer :: rem, m
    yr  = base_yr + off / EFC_DAYS_PER_YEAR
    rem = mod(off, EFC_DAYS_PER_YEAR)          ! 0-based day-of-year
    mon = 1; day = 1
    do m = 12, 1, -1
       if (rem >= EFC_CUMDAYS(m)) then
          mon = m
          day = rem - EFC_CUMDAYS(m) + 1
          exit
       end if
    end do
  end subroutine efc_offset_to_date

end module EfcLigninForcingMod
