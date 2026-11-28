program efc_test_driver
  ! Exercises the REAL EfcLigninForcingMod NetCDF reader + record mapping against
  ! synthetic NetCDF. Usage: efc_test_driver <case> <datadir>. Each case is a
  ! separate process. Exit 0 = pass; nonzero (endrun=3, fail=1) otherwise.
  !
  ! Clock integration (efc_forcing_date / efc_check_coverage) is validated
  ! separately by the ESMF-backed conformity test (efc_clock_conformity /
  ! run_clock_conformity.sh). This driver does NOT call the clock path; it tests
  ! config/OFF, generalized time decoding, record mapping, layers, and values.
  use shr_kind_mod, only : r8 => shr_kind_r8
  use EfcLigninForcingMod
  implicit none

  character(len=64)  :: cse
  character(len=256) :: datadir
  integer :: rec

  call get_command_argument(1, cse)
  call get_command_argument(2, datadir)

  select case (trim(cse))

  ! ---------- default OFF ----------
  case ('off_missing')
     call clear_nml()
     call efc_lignin_init(10)
     if (use_efc_lignin) call fail('off_missing: EFC should be OFF')
     if (efc_ndays /= 0)  call fail('off_missing: no data expected')
     call efc_prepare_record(2019,1,1,rec)
     if (rec /= 0) call fail('off_missing: prepare_record must be 0 when OFF')
     call pass('off_missing')

  case ('off_explicit_unusable')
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

  ! ---------- valid coverage + record mapping ----------
  case ('valid', 'valid_float')
     if (trim(cse) == 'valid') then
        call load('/efc_valid.nc', 10)
     else
        call load('/efc_valid_float.nc', 10)
     end if
     if (efc_ndays /= 2190 .or. efc_nlev /= 10) call fail('valid: header')
     if (efc_date_keys(1) /= 20190101 .or. efc_date_keys(2190) /= 20241231) &
          call fail('valid: coverage keys')
     call expect_prep(2019, 1, 1,    1)
     call expect_prep(2019,12,31,  365)
     call expect_prep(2020, 1, 1,  366)
     call expect_prep(2024,12,31, 2190)
     call expect_val(1,    1,  sval(1,1,21900.0_r8))
     call expect_val(2190,10,  sval(2190,10,21900.0_r8))
     call expect_val(366,  5,  sval(366,5,21900.0_r8))
     call pass(trim(cse))

  case ('offset_repr')
     call load('/efc_offset.nc', 10)        ! origin 2018, first offset 365
     if (efc_date_keys(1) /= 20190101) call fail('offset: first date')
     call expect_prep(2019, 1, 1,   1)
     call expect_prep(2019,12,31, 365)
     call expect_prep(2020,12,31, 730)
     call pass('offset_repr')

  case ('negoffset')
     call load('/efc_negoffset.nc', 10)     ! origin 2019-07-01, first offset -181
     if (efc_date_keys(1) /= 20190101) call fail('negoffset: first date')
     call expect_prep(2019, 1, 1,   1)
     call expect_prep(2019,12,31, 365)
     call pass('negoffset')

  case ('partial_year')
     call load('/efc_partial.nc', 10)       ! 200 days from 2021-03-15
     if (efc_date_keys(1) /= 20210315) call fail('partial: first date')
     call expect_prep(2021, 3,15,   1)
     call expect_prep(2021, 3,16,   2)
     call pass('partial_year')

  case ('lev12')
     call load('/efc_lev12.nc', 12)         ! model nlevdecomp=12
     if (efc_nlev /= 12) call fail('lev12: nlev')
     call pass('lev12')

  case ('constant_layer')
     call load('/efc_constant.nc', 10)      ! already-normalized constant layer accepted
     call expect_val(1,1, 0.5_r8)
     call expect_val(365,10, 0.5_r8)
     call pass('constant_layer')

  ! ---------- time-coordinate rejects ----------
  case ('badcal');       call reject('/efc_badcal.nc', 10)
  case ('badunits');     call reject('/efc_badunits.nc', 10)
  case ('nonmidnight');  call reject('/efc_nonmidnight.nc', 10)
  case ('frac');         call reject('/efc_frac.nc', 10)
  case ('negfrac');      call reject('/efc_negfrac.nc', 10)
  case ('dup');          call reject('/efc_dup.nc', 10)
  case ('gap');          call reject('/efc_gap.nc', 10)
  case ('reorder');      call reject('/efc_reorder.nc', 10)
  case ('aprday31');     call reject('/efc_aprday31.nc', 10)   ! invalid origin Apr 31
  case ('tzsuffix');     call reject('/efc_tzsuffix.nc', 10)   ! trailing timezone in units

  ! ---------- dim / layer rejects ----------
  case ('dimorder');     call reject('/efc_dimorder.nc', 10)
  case ('levrev');       call reject('/efc_levrev.nc', 10)
  case ('levperm');      call reject('/efc_levperm.nc', 10)
  case ('levfrac');      call reject('/efc_levfrac.nc', 10)
  case ('badlev');       call reject('/efc_badlev.nc', 10)     ! file 8 != model 10

  ! ---------- value rejects ----------
  case ('range');        call reject('/efc_range.nc', 10)
  case ('nan');          call reject('/efc_nan.nc', 10)

  case default
     call fail('unknown case '//trim(cse))
  end select

contains

  subroutine load(fname, nlev)
    character(len=*), intent(in) :: fname
    integer, intent(in) :: nlev
    call write_nml('.true.', trim(datadir)//trim(fname))
    call efc_lignin_init(nlev)
    if (.not. use_efc_lignin) call fail('load: expected ON for '//trim(fname))
  end subroutine load

  subroutine reject(fname, nlev)
    character(len=*), intent(in) :: fname
    integer, intent(in) :: nlev
    call write_nml('.true.', trim(datadir)//trim(fname))
    call efc_lignin_init(nlev)
    call fail('reject: init should have aborted for '//trim(fname))
  end subroutine reject

  real(r8) function sval(rec1, lay1, scale)
    integer, intent(in) :: rec1, lay1
    real(r8), intent(in) :: scale
    sval = (real(rec1-1,r8) + real(lay1-1,r8)/100.0_r8) / scale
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
