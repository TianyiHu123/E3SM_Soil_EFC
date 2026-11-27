program efc_test_driver
  ! Exercises the REAL EfcLigninForcingMod (04B correction) against synthetic
  ! NetCDF files. Usage: efc_test_driver <case> <datadir>. Each case is a
  ! separate process. Exit 0 = pass; nonzero (endrun=3, fail=1) otherwise.
  !
  ! Timestep cases pass the BEGINNING-of-interval date to efc_prepare_record,
  ! i.e. exactly the value production EcosystemDynMod obtains from
  ! elm_time_manager::get_prev_date (prevTime = start of current timestep;
  ! verified in components/elm/src/utils/elm_time_manager.F90). We therefore
  ! exercise the real record-resolution + date-match path, not a reimplementation.
  use shr_kind_mod, only : r8 => shr_kind_r8
  use EfcLigninForcingMod
  implicit none

  character(len=64)  :: cse
  character(len=256) :: datadir
  integer :: rec

  call get_command_argument(1, cse)
  call get_command_argument(2, datadir)

  select case (trim(cse))

  ! -------- configuration / retained checks (D) --------
  case ('off_missing')
     call clear_nml()
     call efc_lignin_init(10)
     if (use_efc_lignin) call fail('off_missing: EFC should be OFF')
     if (efc_ndays /= 0)  call fail('off_missing: no data expected')
     ! OFF: efc_prepare_record must be a no-op returning rec=0, no abort
     call efc_prepare_record(2019,1,1,rec)
     if (rec /= 0) call fail('off_missing: prepare_record must return 0 when OFF')
     call pass('off_missing')

  case ('off_explicit_unusable')
     ! explicit OFF with an unusable path -> no NetCDF access, no error
     call write_nml('.false.', '/no/such/path/does_not_exist.nc')
     call efc_lignin_init(10)
     if (use_efc_lignin) call fail('off_explicit: should be OFF')
     call pass('off_explicit_unusable')

  case ('malformed_nml')
     call write_raw_nml('&efc_lignin_inparm'//new_line('a')//'  use_efc_lignin = notabool')
     call efc_lignin_init(10)
     call fail('malformed_nml: should have aborted')

  case ('on_empty_path')
     call write_nml('.true.', '')
     call efc_lignin_init(10)
     call fail('on_empty_path: should have aborted')

  case ('on_missing_file')
     call write_nml('.true.', '/no/such/path/efc.nc')
     call efc_lignin_init(10)
     call fail('on_missing_file: should have aborted')

  ! -------- valid + timestep integration (A) + mapping (C) --------
  case ('valid', 'valid_float')
     if (trim(cse) == 'valid') then
        call write_nml('.true.', trim(datadir)//'/efc_valid.nc')
     else
        call write_nml('.true.', trim(datadir)//'/efc_valid_float.nc')
     end if
     call efc_lignin_init(10)
     if (.not. use_efc_lignin) call fail('valid: should be ON')
     if (efc_ndays /= 2190 .or. efc_nlev /= 10 .or. efc_year0 /= 2019) &
          call fail('valid: header mismatch')
     ! date keys
     if (efc_date_keys(1) /= 20190101 .or. efc_date_keys(365) /= 20191231 .or. &
         efc_date_keys(366) /= 20200101 .or. efc_date_keys(2190) /= 20241231) &
          call fail('valid: date keys')
     ! --- timestep integration table (beginning-of-interval dates) ---
     call expect_prep(2019, 1, 1,    1)   ! startup initial step / Jan 1 interval
     call expect_prep(2019,12,31,  365)   ! interval ending 2020-01-01 00:00
     call expect_prep(2020, 1, 1,  366)   ! first interval of 2020
     call expect_prep(2020, 2,28,  424)   ! no-leap: 2020 has no Feb 29
     call expect_prep(2020, 3, 1,  425)   ! Feb 28 -> Mar 1 (no Feb 29)
     call expect_prep(2024, 2,28, 1884)   ! 2024 (yr idx 5): 1825 + 59
     call expect_prep(2024, 3, 1, 1885)   ! 2024 Mar 1: 1825 + 60 (no Feb 29)
     call expect_prep(2024,12,31, 2190)   ! final physical interval ending 2025-01-01 00:00
     ! dimension/layer value mapping (sentinels) value(rec,lay)=((rec-1)+(lay-1)/100)/3000
     call expect_val(1,    1,  sval(1,1))
     call expect_val(2190, 10, sval(2190,10))
     call expect_val(366,  5,  sval(366,5))
     ! continuation: same date -> same record regardless of prior calls
     call expect_prep(2022, 7, 4, (2022-2019)*365 + 185)
     call pass(trim(cse))

  case ('endpoint_2025')
     ! first interval genuinely beyond forcing: beginning-of-interval 2025-01-01
     call write_nml('.true.', trim(datadir)//'/efc_valid.nc')
     call efc_lignin_init(10)
     call efc_prepare_record(2025,1,1,rec)   ! must abort (endrun)
     call fail('endpoint_2025: 2025-01-01 begin-interval must abort')

  ! -------- time-coordinate validation (B) --------
  case ('badcal');       call reject(trim(datadir)//'/efc_badcal.nc')
  case ('badunits');     call reject(trim(datadir)//'/efc_badunits.nc')
  case ('nonmidnight');  call reject(trim(datadir)//'/efc_nonmidnight.nc')
  case ('frac');         call reject(trim(datadir)//'/efc_frac.nc')
  case ('negfrac');      call reject(trim(datadir)//'/efc_negfrac.nc')
  case ('dup');          call reject(trim(datadir)//'/efc_dup.nc')
  case ('shift');        call reject(trim(datadir)//'/efc_shift.nc')
  case ('short');        call reject(trim(datadir)//'/efc_short.nc')

  ! -------- dimension / layer mapping (C) --------
  case ('dimorder');     call reject(trim(datadir)//'/efc_dimorder.nc')
  case ('levrev');       call reject(trim(datadir)//'/efc_levrev.nc')
  case ('levperm');      call reject(trim(datadir)//'/efc_levperm.nc')
  case ('levfrac');      call reject(trim(datadir)//'/efc_levfrac.nc')
  case ('badlev');       call reject(trim(datadir)//'/efc_badlev.nc')

  ! -------- value checks (retained) --------
  case ('range');        call reject(trim(datadir)//'/efc_range.nc')
  case ('nan');          call reject(trim(datadir)//'/efc_nan.nc')

  case default
     call fail('unknown case '//trim(cse))
  end select

contains

  real(r8) function sval(rec1, lay1)
    integer, intent(in) :: rec1, lay1
    sval = (real(rec1-1,r8) + real(lay1-1,r8)/100.0_r8) / 3000.0_r8
  end function sval

  subroutine expect_prep(y,m,d,want)
    integer, intent(in) :: y,m,d,want
    integer :: r
    call efc_prepare_record(y,m,d,r)
    if (r /= want) then
       write(0,*) 'prep mismatch', y,m,d,' got', r,' want', want
       call fail('expect_prep')
    end if
  end subroutine expect_prep

  subroutine expect_val(rec, lay, want)
    integer,  intent(in) :: rec, lay
    real(r8), intent(in) :: want
    if (abs(efc_lignin_scalar(lay,rec) - want) > 1.0e-12_r8) then
       write(0,*) 'val mismatch rec',rec,'lay',lay,' got',efc_lignin_scalar(lay,rec),' want',want
       call fail('expect_val')
    end if
  end subroutine expect_val

  subroutine reject(path)
    character(len=*), intent(in) :: path
    call write_nml('.true.', path)
    call efc_lignin_init(10)
    call fail('reject: init should have aborted for '//trim(path))
  end subroutine reject

  subroutine write_nml(flag, path)
    character(len=*), intent(in) :: flag, path
    integer :: u
    open(newunit=u, file='efc_lignin.nml', status='replace', action='write')
    write(u,'(a)') '&efc_lignin_inparm'
    write(u,'(a)') '  use_efc_lignin = '//trim(flag)
    write(u,'(a)') "  efc_lignin_file = '"//trim(path)//"'"
    write(u,'(a)') '/'
    close(u)
  end subroutine write_nml

  subroutine write_raw_nml(body)
    character(len=*), intent(in) :: body
    integer :: u
    open(newunit=u, file='efc_lignin.nml', status='replace', action='write')
    write(u,'(a)') trim(body)
    write(u,'(a)') '/'
    close(u)
  end subroutine write_raw_nml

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
