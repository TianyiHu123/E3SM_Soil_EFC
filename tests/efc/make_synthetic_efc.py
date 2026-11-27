#!/usr/bin/env python
"""Generate synthetic EFC-lignin NetCDF files for the Fortran reader tests.

Produces a VALID file (2190 no-leap days 2019-2024, 10 layers, int time) plus a
VALID-float-time variant, and a set of malformed files each of which the reader
must reject. Owner decision: no missing-value (_FillValue/missing_value) cases.

Sentinel scheme (VALID files): efc_lignin_scalar[time=t, levdcmp=j] encodes the
record and layer so the Fortran reader's element selection can be checked
unambiguously, while staying inside [0,1]:
    value(rec1, lay1) = ((rec1-1) + (lay1-1)/100.0) / 3000.0   # 1-based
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


def build_scalar(ndays=NDAYS, nlev=NLEV):
    s = np.empty((ndays, nlev), dtype='f8')
    for t in range(ndays):
        for j in range(nlev):
            s[t, j] = sentinel(t + 1, j + 1)
    return s


def write_file(path, *, ndays=NDAYS, nlev=NLEV, calendar='noleap',
               units='days since 2019-01-01 00:00:00',
               time_offsets=None, time_dtype='i4',
               lev_coord=None, lev_dtype='i4',
               scalar=None, dim_order='time_lev',
               scalar_range_break=False, nan_break=False):
    if os.path.exists(path):
        os.remove(path)
    ds = Dataset(path, 'w', format='NETCDF4')
    ds.createDimension('time', ndays)
    ds.createDimension('levdcmp', nlev)
    tv = ds.createVariable('time', time_dtype, ('time',))
    tv.units = units
    tv.calendar = calendar
    if time_offsets is None:
        time_offsets = np.arange(ndays)
    tv[:] = np.asarray(time_offsets, dtype=time_dtype)
    lv = ds.createVariable('levdcmp', lev_dtype, ('levdcmp',))
    if lev_coord is None:
        lev_coord = np.arange(1, nlev + 1)
    lv[:] = np.asarray(lev_coord, dtype=lev_dtype)
    if scalar is None:
        scalar = build_scalar(ndays, nlev)
        if scalar_range_break:
            scalar[5, 3] = 1.5
        if nan_break:
            scalar[7, 2] = np.nan
    if dim_order == 'time_lev':
        sv = ds.createVariable('efc_lignin_scalar', 'f8', ('time', 'levdcmp'))
        sv[:, :] = scalar
    elif dim_order == 'lev_time':  # scalar attached to (levdcmp,time) on disk -> wrong order
        sv = ds.createVariable('efc_lignin_scalar', 'f8', ('levdcmp', 'time'))
        sv[:, :] = scalar.T
    sv.units = '1'
    ds.close()


def main(outdir):
    os.makedirs(outdir, exist_ok=True)

    # VALID (integer time)
    write_file(os.path.join(outdir, 'efc_valid.nc'))
    # VALID (float time with whole-day values)
    write_file(os.path.join(outdir, 'efc_valid_float.nc'),
               time_offsets=np.arange(NDAYS, dtype='f8'), time_dtype='f8')

    # --- time-coordinate malformed ---
    write_file(os.path.join(outdir, 'efc_badcal.nc'), calendar='gregorian')
    write_file(os.path.join(outdir, 'efc_badunits.nc'),
               units='hours since 2019-01-01 00:00:00')
    write_file(os.path.join(outdir, 'efc_nonmidnight.nc'),
               units='days since 2019-01-01 06:00:00')
    # fractional offsets 0.25,1.25,... stored as float
    write_file(os.path.join(outdir, 'efc_frac.nc'),
               time_offsets=np.arange(NDAYS, dtype='f8') + 0.25, time_dtype='f8')
    # negative fractional first offset
    neg = np.arange(NDAYS, dtype='f8'); neg[0] = -0.5
    write_file(os.path.join(outdir, 'efc_negfrac.nc'),
               time_offsets=neg, time_dtype='f8')
    # duplicate day (offsets not 0..N-1)
    off = np.arange(NDAYS, dtype='i4'); off[100] = off[99]
    write_file(os.path.join(outdir, 'efc_dup.nc'), time_offsets=off)
    # shifted
    write_file(os.path.join(outdir, 'efc_shift.nc'),
               time_offsets=np.arange(1, NDAYS + 1, dtype='i4'))
    # short coverage
    write_file(os.path.join(outdir, 'efc_short.nc'), ndays=365,
               time_offsets=np.arange(365, dtype='i4'),
               scalar=build_scalar(365, NLEV))

    # --- dimension / layer-coordinate malformed ---
    # scalar attached to (levdcmp,time) on disk -> Fortran dim order (time,levdcmp): wrong
    write_file(os.path.join(outdir, 'efc_dimorder.nc'), dim_order='lev_time')
    # reversed layer coordinate 10..1
    write_file(os.path.join(outdir, 'efc_levrev.nc'),
               lev_coord=np.arange(NLEV, 0, -1))
    # permuted layer coordinate
    perm = [1,2,3,4,5,6,7,9,8,10]
    write_file(os.path.join(outdir, 'efc_levperm.nc'), lev_coord=perm)
    # fractional layer IDs (float)
    write_file(os.path.join(outdir, 'efc_levfrac.nc'),
               lev_coord=np.arange(1, NLEV + 1, dtype='f8') + 0.5, lev_dtype='f8')
    # wrong layer count
    write_file(os.path.join(outdir, 'efc_badlev.nc'), nlev=8,
               lev_coord=np.arange(1, 9), scalar=build_scalar(NDAYS, 8))

    # --- value malformed ---
    write_file(os.path.join(outdir, 'efc_range.nc'), scalar_range_break=True)
    write_file(os.path.join(outdir, 'efc_nan.nc'), nan_break=True)

    print('wrote synthetic EFC files to', outdir)
    print('sentinel v(1,1)=%.6f v(2190,10)=%.6f' % (sentinel(1, 1), sentinel(NDAYS, NLEV)))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
