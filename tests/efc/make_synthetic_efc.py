#!/usr/bin/env python
"""Generate synthetic EFC-lignin NetCDF files for the Fortran reader tests.

Covers the GENERALIZED time contract: arbitrary contiguous no-leap daily
coverage (partial years, nonzero/negative whole-day first offsets, midnight
origin anywhere), plus malformed cases that must be rejected. Owner decision:
no missing-value cases.

Sentinel scheme (valid files): efc_lignin_scalar[time=t, levdcmp=j] =
    ((rec-1) + (lay-1)/100) / scale   (1-based), scale chosen to keep [0,1].
Every (day,layer) distinct so element selection can be checked unambiguously.
"""
import os, sys
import numpy as np
from netCDF4 import Dataset

MON_LEN = [31,28,31,30,31,30,31,31,30,31,30,31]   # no-leap


def sentinel(rec1, lay1, scale):
    return ((rec1 - 1) + (lay1 - 1) / 100.0) / scale


def noleap_dates(ndays, y0, m0, d0):
    out = []
    y, m, d = y0, m0, d0
    for _ in range(ndays):
        out.append((y, m, d))
        d += 1
        if d > MON_LEN[m - 1]:
            d = 1; m += 1
            if m > 12:
                m = 1; y += 1
    return out


def build_scalar(ndays, nlev, scale):
    s = np.empty((ndays, nlev), dtype='f8')
    for t in range(ndays):
        for j in range(nlev):
            s[t, j] = sentinel(t + 1, j + 1, scale)
    return s


def write_file(path, *, ndays, nlev=10, calendar='noleap',
               origin=(2019, 1, 1), time_offsets=None, time_dtype='i4',
               lev_coord=None, lev_dtype='i4', scalar=None,
               dim_order='time_lev', scale=None,
               scalar_range_break=False, nan_break=False, constant=False):
    if os.path.exists(path):
        os.remove(path)
    if scale is None:
        scale = max(ndays * nlev, 10)
    oy, om, od = origin
    ds = Dataset(path, 'w', format='NETCDF4')
    ds.createDimension('time', ndays)
    ds.createDimension('levdcmp', nlev)
    tv = ds.createVariable('time', time_dtype, ('time',))
    tv.units = f'days since {oy:04d}-{om:02d}-{od:02d} 00:00:00'
    tv.calendar = calendar
    if time_offsets is None:
        time_offsets = np.arange(ndays)
    tv[:] = np.asarray(time_offsets, dtype=time_dtype)
    lv = ds.createVariable('levdcmp', lev_dtype, ('levdcmp',))
    if lev_coord is None:
        lev_coord = np.arange(1, nlev + 1)
    lv[:] = np.asarray(lev_coord, dtype=lev_dtype)
    if scalar is None:
        if constant:
            scalar = np.full((ndays, nlev), 0.5, dtype='f8')
        else:
            scalar = build_scalar(ndays, nlev, scale)
            if scalar_range_break:
                scalar[min(5, ndays-1), min(3, nlev-1)] = 1.5
            if nan_break:
                scalar[min(7, ndays-1), min(2, nlev-1)] = np.nan
    if dim_order == 'time_lev':
        sv = ds.createVariable('efc_lignin_scalar', 'f8', ('time', 'levdcmp'))
        sv[:, :] = scalar
    else:
        sv = ds.createVariable('efc_lignin_scalar', 'f8', ('levdcmp', 'time'))
        sv[:, :] = scalar.T
    sv.units = '1'
    ds.close()


def main(outdir):
    os.makedirs(outdir, exist_ok=True)

    # VALID (ABBY-like full coverage, int offsets 0..2189)
    write_file(os.path.join(outdir, 'efc_valid.nc'), ndays=2190, origin=(2019, 1, 1))
    # VALID float time (whole days)
    write_file(os.path.join(outdir, 'efc_valid_float.nc'), ndays=2190,
               origin=(2019, 1, 1),
               time_offsets=np.arange(2190, dtype='f8'), time_dtype='f8')
    # VALID longer file (2018-2025, 8 yr) for coverage-containment tests
    write_file(os.path.join(outdir, 'efc_long.nc'), ndays=8*365, origin=(2018, 1, 1))
    # VALID nonzero whole-day first offset (origin 2018-01-01, first offset 365
    # => first date 2019-01-01), equivalent representation of a 2019 start
    write_file(os.path.join(outdir, 'efc_offset.nc'), ndays=730, origin=(2018, 1, 1),
               time_offsets=np.arange(365, 365 + 730, dtype='i4'))
    # VALID negative whole-day first offset (origin 2019-07-01, first offset -181
    # => first date 2019-01-01)
    write_file(os.path.join(outdir, 'efc_negoffset.nc'), ndays=365, origin=(2019, 7, 1),
               time_offsets=np.arange(-181, -181 + 365, dtype='i4'))
    # VALID partial-year (mid-year start, 200 days from 2021-03-15)
    write_file(os.path.join(outdir, 'efc_partial.nc'), ndays=200, origin=(2021, 3, 15))
    # VALID mid-year midnight origin, zero-based
    write_file(os.path.join(outdir, 'efc_midorigin.nc'), ndays=120, origin=(2022, 6, 10))
    # VALID one-year file (reclassified "short": a contained one-year segment is
    # NOT a format error under the general coverage contract)
    write_file(os.path.join(outdir, 'efc_short.nc'), ndays=365, origin=(2019, 1, 1))

    # --- malformed TIME ---
    write_file(os.path.join(outdir, 'efc_badcal.nc'), ndays=365, calendar='gregorian')
    write_file(os.path.join(outdir, 'efc_badunits.nc'), ndays=365)  # patched below
    # patch efc_badunits to an unsupported units string
    with Dataset(os.path.join(outdir, 'efc_badunits.nc'), 'a') as d:
        d.variables['time'].units = 'hours since 2019-01-01 00:00:00'
    # non-midnight origin reference
    write_file(os.path.join(outdir, 'efc_nonmidnight.nc'), ndays=365)
    with Dataset(os.path.join(outdir, 'efc_nonmidnight.nc'), 'a') as d:
        d.variables['time'].units = 'days since 2019-01-01 06:00:00'
    # invalid origin date: April 31 (month-specific no-leap limit)
    write_file(os.path.join(outdir, 'efc_aprday31.nc'), ndays=365)
    with Dataset(os.path.join(outdir, 'efc_aprday31.nc'), 'a') as d:
        d.variables['time'].units = 'days since 2019-04-31 00:00:00'
    # trailing timezone suffix whose meaning is not processed
    write_file(os.path.join(outdir, 'efc_tzsuffix.nc'), ndays=365)
    with Dataset(os.path.join(outdir, 'efc_tzsuffix.nc'), 'a') as d:
        d.variables['time'].units = 'days since 2019-01-01 00:00:00 +00:00'
    # fractional offsets
    write_file(os.path.join(outdir, 'efc_frac.nc'), ndays=365,
               time_offsets=np.arange(365, dtype='f8') + 0.25, time_dtype='f8')
    # negative FRACTIONAL first offset (invalid: not whole day)
    negf = np.arange(365, dtype='f8'); negf[0] = -0.5
    write_file(os.path.join(outdir, 'efc_negfrac.nc'), ndays=365,
               time_offsets=negf, time_dtype='f8')
    # duplicate day (non-contiguous)
    dup = np.arange(365, dtype='i4'); dup[100] = dup[99]
    write_file(os.path.join(outdir, 'efc_dup.nc'), ndays=365, time_offsets=dup)
    # gap (skip a day)
    gap = np.arange(365, dtype='i4'); gap[200:] += 1
    write_file(os.path.join(outdir, 'efc_gap.nc'), ndays=365, time_offsets=gap)
    # reordered
    reo = np.arange(365, dtype='i4'); reo[10], reo[11] = reo[11], reo[10]
    write_file(os.path.join(outdir, 'efc_reorder.nc'), ndays=365, time_offsets=reo)

    # --- malformed DIM / LAYER ---
    write_file(os.path.join(outdir, 'efc_dimorder.nc'), ndays=365, dim_order='lev_time')
    write_file(os.path.join(outdir, 'efc_levrev.nc'), ndays=365,
               lev_coord=np.arange(10, 0, -1))
    write_file(os.path.join(outdir, 'efc_levperm.nc'), ndays=365,
               lev_coord=[1,2,3,4,5,6,7,9,8,10])
    write_file(os.path.join(outdir, 'efc_levfrac.nc'), ndays=365,
               lev_coord=np.arange(1, 11, dtype='f8') + 0.5, lev_dtype='f8')
    # count mismatch vs model nlevdecomp(=10): file has 8 layers
    write_file(os.path.join(outdir, 'efc_badlev.nc'), ndays=365, nlev=8,
               lev_coord=np.arange(1, 9), scalar=build_scalar(365, 8, 3650))
    # a DIFFERENT matching count (nlev=12) to prove removal of the literal 10:
    # reader called with model nlevdecomp=12 should accept this.
    write_file(os.path.join(outdir, 'efc_lev12.nc'), ndays=365, nlev=12,
               lev_coord=np.arange(1, 13), scalar=build_scalar(365, 12, 4380))

    # --- VALUE malformed / normalization ---
    write_file(os.path.join(outdir, 'efc_range.nc'), ndays=365, scalar_range_break=True)
    write_file(os.path.join(outdir, 'efc_nan.nc'), ndays=365, nan_break=True)
    # constant (already-normalized) layer => MUST be accepted
    write_file(os.path.join(outdir, 'efc_constant.nc'), ndays=365, constant=True)

    print('wrote synthetic EFC files to', outdir)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
