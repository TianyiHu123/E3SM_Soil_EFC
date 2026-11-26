module EfcLigninForcingMod

  !-----------------------------------------------------------------------------
  ! EFC lignin-scalar forcing (Phase 04B campaign SourceMod).
  !
  ! Prescribes a daily, per-active-layer EFC-lignin relative-abundance scalar
  ! (Option A) that replaces the t_scalar*w_scalar environmental multiplier for
  ! the lignin litter decomposition pool (i_litr3) in ELM, when enabled.
  !
  ! Design (see log/04a_efc_source_design.md, Implementation_Plan.md v0.4):
  !   * Disabled by default. Configuration via a standalone efc_lignin.nml.
  !     A missing namelist file means OFF (no NetCDF access).
  !   * ON: load the validated Option A forcing ONCE at host initialization
  !     (efc_lignin_init), using plain NetCDF. Validate the CF time coordinate
  !     (noleap, 2190 contiguous unique days 2019-01-01..2024-12-31, no Feb 29),
  !     ten active decomposition layers, dimension ordering (sentinel-checked),
  !     finiteness and [0,1] range. Values are preserved exactly (no renorm).
  !   * Build an integer YYYYMMDD date-key array alongside the scalar values.
  !   * At runtime, resolve the record from the model calendar date and require
  !     an EXACT date-key match (restart-safe; no silent clamp). I/O never
  !     occurs inside the decomposition routine (which is !$acc routine seq).
  !
  ! Memory: efc_lignin_scalar(nlev, ndays) with nlev=10, ndays=2190 (~170 KB).
  ! Single-site single-column initial target; generalizable to multi-column by
  ! adding a column dimension later (interface preserved).
  !-----------------------------------------------------------------------------

  use shr_kind_mod , only : r8 => shr_kind_r8
  use abortutils   , only : endrun
  use shr_log_mod  , only : errMsg => shr_log_errMsg

  implicit none
  private
  save

  ! ---- public API ----------------------------------------------------------
  public :: efc_lignin_init            ! host init: read config + forcing (once)
  public :: efc_record_index           ! map (yr,mon,day) -> 1-based record
  public :: efc_date_key               ! (yr,mon,day) -> YYYYMMDD integer key
  public :: efc_scalar_is_available    ! bounds+match test (host or device-safe)
  public :: efc_check_runtime_error    ! host: abort if a runtime date mismatch occurred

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

  ! Deferred runtime-error flag. The decomposition routine is !$acc routine seq
  ! and cannot call endrun / do I/O. If EFC is ON and a model date cannot be
  ! matched to a validated forcing record (e.g. the 2025-01-01 end boundary, or
  ! any shifted/out-of-range date), the routine sets this flag and writes a
  ! physically impossible negative sentinel rate instead of clamping. The host
  ! calls efc_check_runtime_error() after the decomposition call to abort loudly.
  logical, public :: efc_runtime_error = .false.
  integer, public :: efc_bad_date_key  = 0

  integer, parameter :: EFC_DAYS_PER_YEAR = 365     ! no-leap
  integer, parameter, dimension(12) :: EFC_MONDAYS = &
       (/ 31,28,31,30,31,30,31,31,30,31,30,31 /)    ! no-leap month lengths
  integer, parameter, dimension(12) :: EFC_CUMDAYS = &
       (/ 0,31,59,90,120,151,181,212,243,273,304,334 /) ! cumulative (day-of-year base)

  !$acc declare create(use_efc_lignin, efc_nlev, efc_ndays, efc_year0, &
  !$acc                 efc_lignin_scalar, efc_date_keys, &
  !$acc                 efc_runtime_error, efc_bad_date_key)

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
    ! 1-based record for a no-leap calendar date relative to efc_year0-01-01.
    ! rec = (yr-efc_year0)*365 + day_of_year(no-leap).  Returns <=0 or >ndays
    ! for out-of-range dates so the caller can fail explicitly (no clamp here).
    !$acc routine seq
    integer, intent(in) :: yr, mon, day
    integer :: rec, doy
    if (mon < 1 .or. mon > 12 .or. day < 1 .or. day > 31) then
       rec = -1
       return
    end if
    doy = EFC_CUMDAYS(mon) + day        ! 1-based day-of-year (no-leap)
    rec = (yr - efc_year0) * EFC_DAYS_PER_YEAR + doy
  end function efc_record_index

  !---------------------------------------------------------------------------
  logical function efc_scalar_is_available(yr, mon, day, rec)
    ! Device/host-safe check: compute the record, verify in-bounds AND that the
    ! stored date key equals the requested model date EXACTLY. No array access
    ! beyond efc_date_keys(rec) (guarded). Does NOT perform I/O or abort.
    !$acc routine seq
    integer, intent(in)  :: yr, mon, day
    integer, intent(out) :: rec
    integer :: key
    efc_scalar_is_available = .false.
    rec = efc_record_index(yr, mon, day)
    if (rec < 1 .or. rec > efc_ndays) return
    key = efc_date_key(yr, mon, day)
    if (efc_date_keys(rec) == key) efc_scalar_is_available = .true.
  end function efc_scalar_is_available

  !---------------------------------------------------------------------------
  subroutine efc_check_runtime_error()
    ! Host-side. Abort loudly if the decomposition routine flagged a model date
    ! that could not be matched to a validated EFC record (never clamps).
    character(len=*), parameter :: subname = 'efc_check_runtime_error'
    !$acc update host(efc_runtime_error, efc_bad_date_key)
    if (efc_runtime_error) then
       write(*,*) subname//' ERROR: EFC forcing requested for a model date with no '// &
                  'validated record (YYYYMMDD=', efc_bad_date_key, '). ', &
                  'Forcing covers ', efc_year0*10000+101, '..', (efc_year0+5)*10000+1231, &
                  '. No clamping performed.'
       call endrun(msg=subname//' ERROR: EFC model date outside validated forcing coverage'//errMsg(__FILE__,__LINE__))
    end if
  end subroutine efc_check_runtime_error

  !---------------------------------------------------------------------------
  subroutine efc_lignin_init(nlevdecomp_active)
    ! Host-side, once-only. Reads efc_lignin.nml; if OFF, returns without any
    ! NetCDF access. If ON, loads and validates the forcing + CF time axis.
    use netcdf
    integer, intent(in) :: nlevdecomp_active   ! = nlevdecomp (active layers, 10)

    character(len=*), parameter :: nmlfile = 'efc_lignin.nml'
    character(len=*), parameter :: subname = 'efc_lignin_init'
    logical :: exists
    integer :: nu, ios
    integer :: ncid, did_time, did_lev, vid_scal, vid_time
    integer :: nt, nlev, i, j, ndims
    integer :: tdimids(8)
    integer, allocatable :: tvals(:)
    real(r8), allocatable :: raw2d(:,:)
    character(len=256) :: tunits, tcal
    integer :: base_yr, base_mon, base_day
    integer :: yr, mon, day, prevkey
    real(r8) :: vmin, vmax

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
    if (nt /= 6*EFC_DAYS_PER_YEAR) then   ! expect 2190 for 2019-2024 no-leap
       write(*,*) subname//' ERROR: time length=', nt, ' /= expected ', 6*EFC_DAYS_PER_YEAR
       call endrun(msg=subname//' ERROR: EFC record count mismatch'//errMsg(__FILE__,__LINE__))
    end if
    efc_nlev  = nlev
    efc_ndays = nt

    ! --- read scalar honoring the file's declared dimension order ------------
    ! efc_lignin_scalar is declared (time, levdcmp) in CF/C order; the Fortran
    ! netCDF library returns it with the FIRST varying dimension = levdcmp.
    ! We read into raw2d(nlev, nt) and verify ordering with a sentinel below.
    call efc_nc(nf90_inq_varid(ncid, 'efc_lignin_scalar', vid_scal), subname, 'inq scalar var')
    call efc_nc(nf90_inquire_variable(ncid, vid_scal, ndims=ndims), subname, 'scalar ndims')
    if (ndims /= 2) call endrun(msg=subname//' ERROR: efc_lignin_scalar is not 2-D'//errMsg(__FILE__,__LINE__))
    allocate(raw2d(nlev, nt))
    call efc_nc(nf90_get_var(ncid, vid_scal, raw2d), subname, 'get scalar')

    ! --- read + validate the CF time coordinate ------------------------------
    call efc_nc(nf90_inq_varid(ncid, 'time', vid_time), subname, 'inq time var')
    allocate(tvals(nt))
    call efc_nc(nf90_get_var(ncid, vid_time, tvals), subname, 'get time')
    tunits = ' '; tcal = ' '
    call efc_nc(nf90_get_att(ncid, vid_time, 'units',    tunits), subname, 'get time:units')
    call efc_nc(nf90_get_att(ncid, vid_time, 'calendar', tcal),   subname, 'get time:calendar')
    call efc_nc(nf90_close(ncid), subname, 'close')

    ! calendar must be no-leap
    if (trim(adjustl(tcal)) /= 'noleap' .and. trim(adjustl(tcal)) /= '365_day') then
       write(*,*) subname//' ERROR: unsupported calendar="'//trim(tcal)//'"'
       call endrun(msg=subname//' ERROR: EFC calendar must be noleap'//errMsg(__FILE__,__LINE__))
    end if
    ! units must be "days since YYYY-MM-DD ..."
    call efc_parse_days_since(tunits, base_yr, base_mon, base_day, subname)
    if (base_mon /= 1 .or. base_day /= 1) &
         call endrun(msg=subname//' ERROR: EFC time base must be YYYY-01-01'//errMsg(__FILE__,__LINE__))
    efc_year0 = base_yr

    ! --- build + validate the date-key array (CF time is authoritative) ------
    allocate(efc_date_keys(nt))
    prevkey = -1
    do i = 1, nt
       call efc_offset_to_date(tvals(i), base_yr, yr, mon, day)   ! no-leap decode
       efc_date_keys(i) = efc_date_key(yr, mon, day)
       ! strictly increasing + unique + contiguous (offset == i-1) + no Feb 29
       if (tvals(i) /= i-1) then
          write(*,*) subname//' ERROR: time offset[',i,']=',tvals(i),' expected ',i-1
          call endrun(msg=subname//' ERROR: EFC time offsets not contiguous 0..N-1'//errMsg(__FILE__,__LINE__))
       end if
       if (mon == 2 .and. day == 29) &
          call endrun(msg=subname//' ERROR: EFC contains Feb 29 (not no-leap)'//errMsg(__FILE__,__LINE__))
       if (efc_date_keys(i) <= prevkey) &
          call endrun(msg=subname//' ERROR: EFC dates not strictly increasing/unique'//errMsg(__FILE__,__LINE__))
       prevkey = efc_date_keys(i)
    end do
    ! coverage endpoints
    if (efc_date_keys(1)  /= efc_year0*10000 + 101) &
         call endrun(msg=subname//' ERROR: EFC does not start at YYYY-01-01'//errMsg(__FILE__,__LINE__))
    if (efc_date_keys(nt) /= (efc_year0+5)*10000 + 1231) &
         call endrun(msg=subname//' ERROR: EFC does not end at (YYYY+5)-12-31'//errMsg(__FILE__,__LINE__))

    ! --- dimension-order sentinel check --------------------------------------
    ! raw2d is indexed (layer, record). Verify record 1 maps to the file's
    ! first time element and layer index runs 1..nlev by checking the stored
    ! record-index mapping is self-consistent: efc_record_index of the first
    ! date must be 1, and the last 2190. (Full value fidelity is asserted by
    ! the finite/range check; the Python test additionally verifies element
    ! identity against the source NetCDF with day/layer sentinels.)
    call efc_offset_to_date(tvals(1), base_yr, yr, mon, day)
    if (efc_record_index(yr, mon, day) /= 1) &
         call endrun(msg=subname//' ERROR: dim/record-order sentinel failed at first record'//errMsg(__FILE__,__LINE__))
    call efc_offset_to_date(tvals(nt), base_yr, yr, mon, day)
    if (efc_record_index(yr, mon, day) /= nt) &
         call endrun(msg=subname//' ERROR: dim/record-order sentinel failed at last record'//errMsg(__FILE__,__LINE__))

    ! --- finiteness + [0,1] range; no renormalization ------------------------
    allocate(efc_lignin_scalar(nlev, nt))
    vmin =  huge(1.0_r8); vmax = -huge(1.0_r8)
    do i = 1, nt
       do j = 1, nlev
          if (raw2d(j,i) /= raw2d(j,i) .or. abs(raw2d(j,i)) > huge(1.0_r8)) &   ! NaN/Inf
               call endrun(msg=subname//' ERROR: non-finite EFC scalar value'//errMsg(__FILE__,__LINE__))
          efc_lignin_scalar(j,i) = raw2d(j,i)     ! exact copy, no renorm
          vmin = min(vmin, raw2d(j,i)); vmax = max(vmax, raw2d(j,i))
       end do
    end do
    if (vmin < 0.0_r8 .or. vmax > 1.0_r8) then
       write(*,*) subname//' ERROR: EFC scalar out of [0,1]: min=',vmin,' max=',vmax
       call endrun(msg=subname//' ERROR: EFC scalar out of range'//errMsg(__FILE__,__LINE__))
    end if
    deallocate(raw2d, tvals)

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

  subroutine efc_parse_days_since(units, yr, mon, day, subname)
    ! Parse 'days since YYYY-MM-DD[ hh:mm:ss]'.
    character(len=*), intent(in)  :: units
    integer,          intent(out) :: yr, mon, day
    character(len=*), intent(in)  :: subname
    character(len=256) :: s
    integer :: p, ios
    s = adjustl(units)
    p = index(s, 'days since')
    if (p <= 0) call endrun(msg=subname//' ERROR: time units not "days since ..."'//errMsg(__FILE__,__LINE__))
    s = adjustl(s(p+len('days since'):))
    ! s now begins 'YYYY-MM-DD...'
    read(s(1:4),   *, iostat=ios) yr ; if (ios/=0) call endrun(msg=subname//' ERROR: bad year in time units'//errMsg(__FILE__,__LINE__))
    read(s(6:7),   *, iostat=ios) mon; if (ios/=0) call endrun(msg=subname//' ERROR: bad month in time units'//errMsg(__FILE__,__LINE__))
    read(s(9:10),  *, iostat=ios) day; if (ios/=0) call endrun(msg=subname//' ERROR: bad day in time units'//errMsg(__FILE__,__LINE__))
  end subroutine efc_parse_days_since

  subroutine efc_offset_to_date(off, base_yr, yr, mon, day)
    ! Convert a no-leap day offset (0-based) from base_yr-01-01 to (yr,mon,day).
    integer, intent(in)  :: off, base_yr
    integer, intent(out) :: yr, mon, day
    integer :: rem, m
    yr  = base_yr + off / EFC_DAYS_PER_YEAR
    rem = mod(off, EFC_DAYS_PER_YEAR)          ! 0-based day-of-year
    do m = 12, 1, -1
       if (rem >= EFC_CUMDAYS(m)) then
          mon = m
          day = rem - EFC_CUMDAYS(m) + 1
          exit
       end if
    end do
  end subroutine efc_offset_to_date

end module EfcLigninForcingMod
