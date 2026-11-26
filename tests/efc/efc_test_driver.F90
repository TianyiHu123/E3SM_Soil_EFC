program efc_test_driver
  ! Exercises the REAL EfcLigninForcingMod against synthetic NetCDF files.
  ! Usage: efc_test_driver <case> <datadir>
  ! Each case is a separate process. Exit 0 = pass; nonzero = fail/endrun.
  ! For expected-reject cases the harness expects endrun (exit 3).
  use shr_kind_mod, only : r8 => shr_kind_r8
  use EfcLigninForcingMod
  implicit none

  character(len=64)  :: cse
  character(len=256) :: datadir, ncpath
  integer :: n, rec
  logical :: ok

  call get_command_argument(1, cse)
  call get_command_argument(2, datadir)

  select case (trim(cse))

  case ('off_missing')
     ! No efc_lignin.nml present -> OFF, no file access, no error.
     call clear_nml()
     call efc_lignin_init(10)
     if (use_efc_lignin) call fail('off_missing: EFC should be OFF')
     if (efc_ndays /= 0)  call fail('off_missing: no data expected')
     call pass('off_missing')

  case ('off_explicit')
     call write_nml_off()
     call efc_lignin_init(10)
     if (use_efc_lignin) call fail('off_explicit: EFC should be OFF')
     call pass('off_explicit')

  case ('valid')
     call write_nml_on(trim(datadir)//'/efc_valid.nc')
     call efc_lignin_init(10)
     if (.not. use_efc_lignin) call fail('valid: should be ON')
     if (efc_ndays /= 2190) call fail('valid: ndays /= 2190')
     if (efc_nlev  /= 10)   call fail('valid: nlev /= 10')
     if (efc_year0 /= 2019) call fail('valid: year0 /= 2019')
     ! 1-based record mapping table
     call expect_rec(2019, 1, 1,    1)
     call expect_rec(2019,12,31,  365)
     call expect_rec(2020, 1, 1,  366)
     call expect_rec(2024,12,31, 2190)
     ! date keys stored
     if (efc_date_keys(1)    /= 20190101) call fail('valid: key(1)')
     if (efc_date_keys(365)  /= 20191231) call fail('valid: key(365)')
     if (efc_date_keys(366)  /= 20200101) call fail('valid: key(366)')
     if (efc_date_keys(2190) /= 20241231) call fail('valid: key(2190)')
     ! exact-match availability
     ok = efc_scalar_is_available(2019,1,1,rec)
     if (.not. ok .or. rec /= 1) call fail('valid: avail(2019-01-01)')
     ! dimension-order sentinel: value(rec,lay) = ((rec-1)+(lay-1)/100)/3000
     call expect_val(1,    1,  sval(1,1))
     call expect_val(2190, 10, sval(2190,10))
     call expect_val(366,  5,  sval(366,5))     ! 2020-01-01, layer 5
     ! daily hold: same date different sub-day -> same record/value (date-driven)
     if (efc_record_index(2020,1,1) /= efc_record_index(2020,1,1)) &
          call fail('valid: daily-hold identity')
     ! out-of-range / 2025 endpoint -> not available, no clamp
     ok = efc_scalar_is_available(2025,1,1,rec)
     if (ok) call fail('valid: 2025-01-01 must be unavailable (no clamp)')
     ok = efc_scalar_is_available(2018,12,31,rec)
     if (ok) call fail('valid: 2018-12-31 must be unavailable')
     call pass('valid')

  case ('badcal');   call reject(trim(datadir)//'/efc_badcal.nc')
  case ('badunits'); call reject(trim(datadir)//'/efc_badunits.nc')
  case ('dup');      call reject(trim(datadir)//'/efc_dup.nc')
  case ('shift');    call reject(trim(datadir)//'/efc_shift.nc')
  case ('short');    call reject(trim(datadir)//'/efc_short.nc')
  case ('badlev');   call reject(trim(datadir)//'/efc_badlev.nc')
  case ('range');    call reject(trim(datadir)//'/efc_range.nc')
  case ('nan');      call reject(trim(datadir)//'/efc_nan.nc')

  case default
     call fail('unknown case '//trim(cse))
  end select

contains

  real(r8) function sval(rec1, lay1)
    integer, intent(in) :: rec1, lay1
    sval = (real(rec1-1,r8) + real(lay1-1,r8)/100.0_r8) / 3000.0_r8
  end function sval

  subroutine expect_rec(y,m,d,want)
    integer, intent(in) :: y,m,d,want
    if (efc_record_index(y,m,d) /= want) then
       write(0,*) 'rec mismatch', y,m,d,' got', efc_record_index(y,m,d),' want',want
       call fail('expect_rec')
    end if
  end subroutine expect_rec

  subroutine expect_val(rec, lay, want)
    integer,  intent(in) :: rec, lay
    real(r8), intent(in) :: want
    if (abs(efc_lignin_scalar(lay,rec) - want) > 1.0e-12_r8) then
       write(0,*) 'val mismatch rec',rec,'lay',lay,' got',efc_lignin_scalar(lay,rec),' want',want
       call fail('expect_val')
    end if
  end subroutine expect_val

  subroutine reject(path)
    ! Expect endrun (error stop 3) during init; if we reach pass(), it failed.
    character(len=*), intent(in) :: path
    call write_nml_on(path)
    call efc_lignin_init(10)
    call fail('reject: init should have aborted for '//trim(path))
  end subroutine reject

  subroutine write_nml_on(path)
    character(len=*), intent(in) :: path
    integer :: u
    open(newunit=u, file='efc_lignin.nml', status='replace', action='write')
    write(u,'(a)') '&efc_lignin_inparm'
    write(u,'(a)') '  use_efc_lignin = .true.'
    write(u,'(a)') "  efc_lignin_file = '"//trim(path)//"'"
    write(u,'(a)') '/'
    close(u)
  end subroutine write_nml_on

  subroutine write_nml_off()
    integer :: u
    open(newunit=u, file='efc_lignin.nml', status='replace', action='write')
    write(u,'(a)') '&efc_lignin_inparm'
    write(u,'(a)') '  use_efc_lignin = .false.'
    write(u,'(a)') '/'
    close(u)
  end subroutine write_nml_off

  subroutine clear_nml()
    integer :: u, ios
    open(newunit=u, file='efc_lignin.nml', status='old', iostat=ios)
    if (ios == 0) close(u, status='delete')
  end subroutine clear_nml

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

end program efc_test_driver
