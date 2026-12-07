"""Fail-closed physical annual h0 interval audit for 06D final spinup."""
from pathlib import Path

import numpy as np
from cftime import DatetimeNoLeap
from netCDF4 import Dataset, num2date


BOUND_TOL_DAYS = 1e-6


def _date(value, units):
    date = num2date(value, units, calendar='noleap', only_use_cftime_datetimes=True)
    if (date.month, date.day, date.hour, date.minute, date.second, date.microsecond) != (1, 1, 0, 0, 0, 0):
        raise ValueError(f'annual bound is not physical Jan 1 midnight: {date}')
    return date


def audit_annual_h0(run, case, start_year, years):
    """Require each declared noleap year exactly once; reject every malformed nonzero record."""
    run = Path(run)
    files = sorted(run.glob(case + '.elm.h0.*.nc'))
    if not files:
        raise ValueError('annual h0 files missing: ' + str(run))
    expected = [(DatetimeNoLeap(y, 1, 1), DatetimeNoLeap(y + 1, 1, 1))
                for y in range(start_year, start_year + years)]
    observed = []
    zero_records = []
    for path in files:
        with Dataset(path) as nc:
            if 'time' not in nc.variables or 'time_bounds' not in nc.variables:
                raise ValueError(f'annual time/time_bounds missing: {path}')
            time = nc['time']
            if getattr(time, 'calendar', None) not in ('noleap', '365_day'):
                raise ValueError(f'annual calendar is not noleap: {path}')
            bounds = np.ma.filled(nc['time_bounds'][:], np.nan).astype(float)
            if bounds.ndim != 2 or bounds.shape[1] != 2 or bounds.shape[0] != len(time):
                raise ValueError(f'annual time_bounds shape mismatch: {path}')
            for name in ('TOTSOMC', 'TOTSOMN'):
                if name not in nc.variables:
                    raise ValueError(f'annual {name} missing: {path}')
                values = np.ma.filled(nc[name][:], np.nan).astype(float)
                if not np.isfinite(values).all() or (values < 0).any():
                    raise ValueError(f'annual {name} masked, nonfinite or negative: {path}')
            for i, (low, high) in enumerate(bounds):
                if not np.isfinite((low, high)).all() or high < low - BOUND_TOL_DAYS:
                    raise ValueError(f'annual invalid physical bound: {path} record {i}')
                if abs(high - low) <= BOUND_TOL_DAYS:
                    date = _date(low, time.units)
                    if date != expected[0][0] or len(zero_records):
                        raise ValueError(f'unexpected zero-duration annual initialization: {path} record {i}')
                    zero_records.append({'path': str(path), 'record': i})
                    continue
                if abs((high - low) - 365) > BOUND_TOL_DAYS:
                    raise ValueError(f'malformed nonzero annual interval: {path} record {i}')
                interval = (_date(low, time.units), _date(high, time.units))
                observed.append((interval, str(path), i))
    if len(observed) != years:
        raise ValueError(f'annual interval count: expected {years}, found {len(observed)}')
    observed.sort(key=lambda row: row[0][0])
    for i, (interval, path, record) in enumerate(observed):
        if interval != expected[i]:
            raise ValueError(f'annual interval missing, duplicate, shifted or overlapping at year '
                             f'{start_year+i}: found {interval} in {path} record {record}')
    return {'intervals': years, 'start': str(expected[0][0])[:10],
            'end_exclusive': str(expected[-1][1])[:10], 'files': len(files),
            'zero_initialization_records': zero_records}
