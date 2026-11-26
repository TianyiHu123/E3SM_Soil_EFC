#!/usr/bin/env python
"""Generate synthetic EFC-lignin NetCDF files for the Fortran reader tests.

Produces one VALID file (2190 no-leap days 2019-2024, 10 layers) plus a set of
malformed files that each must be rejected by EfcLigninForcingMod's validation.

Sentinel scheme (VALID file): efc_lignin_scalar[time=t, levdcmp=j] encodes the
record and layer so the Fortran reader's element selection can be checked
unambiguously, while staying inside [0,1]:

    value(rec1, lay1) = ((rec1-1) + (lay1-1)/100.0) / 3000.0      # rec1,lay1 1-based

For (rec=1,lay=1) -> 0.0 ; (rec=2190,lay=10) -> (2189+0.09)/3000 ~ 0.7297.
All strictly in [0,1], every (day,layer) distinct.
"""
import os, sys
import numpy as np
from netCDF4 import Dataset

NDAYS = 2190           # 6 * 365 (no-leap)
NLEV  = 10
YEAR0 = 2019
MON_LEN = [31,28,31,30,31,30,31,31,30,31,30,31]   # no-leap


def sentinel(rec1, lay1):
    return ((rec1 - 1) + (lay1 - 1) / 100.0) / 3000.0


def noleap_dates(ndays, year0):
    """Return list of (yyyymmdd int) for ndays contiguous no-leap days."""
    out = []
    y, m, d = year0, 1, 1
    for _ in range(ndays):
        out.append(y * 10000 + m * 100 + d)
        d += 1
        if d > MON_LEN[m - 1]:
            d = 1; m += 1
            if m > 12:
                m = 1; y += 1
    return out


def write_file(path, *, ndays=NDAYS, nlev=NLEV, calendar='noleap',
               units='days since 2019-01-01 00:00:00',
               time_offsets=None, scalar=None, dim_order='time_lev',
               scalar_range_break=False, nan_break=False):
    if os.path.exists(path):
        os.remove(path)
    ds = Dataset(path, 'w', format='NETCDF4')
    ds.createDimension('time', ndays)
    ds.createDimension('levdcmp', nlev)
    tv = ds.createVariable('time', 'i4', ('time',))
    tv.units = units
    tv.calendar = calendar
    if time_offsets is None:
        time_offsets = np.arange(ndays, dtype='i4')
    tv[:] = time_offsets
    lv = ds.createVariable('levdcmp', 'i4', ('levdcmp',))
    lv[:] = np.arange(1, nlev + 1)
    if scalar is None:
        scalar = np.empty((ndays, nlev), dtype='f8')
        for t in range(ndays):
            for j in range(nlev):
                scalar[t, j] = sentinel(t + 1, j + 1)
        if scalar_range_break:
            scalar[5, 3] = 1.5          # out of [0,1]
        if nan_break:
            scalar[7, 2] = np.nan
    if dim_order == 'time_lev':
        sv = ds.createVariable('efc_lignin_scalar', 'f8', ('time', 'levdcmp'))
        sv[:, :] = scalar
    else:  # reversed dimension order (should be rejected by sentinel/shape)
        sv = ds.createVariable('efc_lignin_scalar', 'f8', ('levdcmp', 'time'))
        sv[:, :] = scalar.T
    sv.units = '1'
    ds.close()


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    dates = noleap_dates(NDAYS, YEAR0)
    assert dates[0] == 20190101 and dates[-1] == 20241231 and len(dates) == NDAYS
    assert 20200229 not in dates and 20240229 not in dates  # no-leap: no Feb 29

    # VALID
    write_file(os.path.join(outdir, 'efc_valid.nc'))

    # malformed cases
    write_file(os.path.join(outdir, 'efc_badcal.nc'), calendar='gregorian')
    write_file(os.path.join(outdir, 'efc_badunits.nc'),
               units='hours since 2019-01-01 00:00:00')

    # non-contiguous: duplicate a day (offset array not 0..N-1)
    off = np.arange(NDAYS, dtype='i4'); off[100] = off[99]
    write_file(os.path.join(outdir, 'efc_dup.nc'), time_offsets=off)

    # shifted: offsets start at 1 (first date 2019-01-02)
    write_file(os.path.join(outdir, 'efc_shift.nc'),
               time_offsets=np.arange(1, NDAYS + 1, dtype='i4'))

    # short coverage (one year)
    write_file(os.path.join(outdir, 'efc_short.nc'), ndays=365,
               time_offsets=np.arange(365, dtype='i4'),
               scalar=np.array([[sentinel(t + 1, j + 1) for j in range(NLEV)]
                                for t in range(365)], dtype='f8'))

    # wrong layer count
    write_file(os.path.join(outdir, 'efc_badlev.nc'), nlev=8,
               scalar=np.array([[sentinel(t + 1, j + 1) for j in range(8)]
                                for t in range(NDAYS)], dtype='f8'))

    # out-of-range value
    write_file(os.path.join(outdir, 'efc_range.nc'), scalar_range_break=True)

    # non-finite value
    write_file(os.path.join(outdir, 'efc_nan.nc'), nan_break=True)

    print('wrote synthetic EFC files to', outdir)
    print('sentinel checks: v(1,1)=%.6f v(2190,10)=%.6f'
          % (sentinel(1, 1), sentinel(NDAYS, NLEV)))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
