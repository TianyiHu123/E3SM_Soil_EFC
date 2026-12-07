import tempfile
import unittest
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from scripts.annual_06d import audit_annual_h0


class AnnualIntervals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.case = 'TEST_I1850CNPRDCTCBC'

    def make(self, name, bounds):
        path = self.root / f'{self.case}.elm.h0.{name}.nc'
        with Dataset(path, 'w') as nc:
            nc.createDimension('time', len(bounds))
            nc.createDimension('nbnd', 2)
            t = nc.createVariable('time', 'f8', ('time',))
            t.units = 'days since 0201-01-01 00:00:00'
            t.calendar = 'noleap'
            t[:] = [hi for _, hi in bounds]
            nc.createVariable('time_bounds', 'f8', ('time', 'nbnd'))[:] = bounds
            for var in ('TOTSOMC', 'TOTSOMN'):
                nc.createVariable(var, 'f8', ('time',))[:] = np.ones(len(bounds))
        return path

    def test_exact_and_zero_initialization(self):
        self.make('0201', [(0, 0)])
        self.make('0202', [(0, 365)])
        self.make('0203', [(365, 730)])
        self.assertEqual(audit_annual_h0(self.root, self.case, 201, 2)['intervals'], 2)

    def test_missing_duplicate_shifted_and_malformed(self):
        cases = (
            ([(0, 365)], 'count'),
            ([(0, 365), (0, 365)], 'interval'),
            ([(0, 365), (366, 731)], 'bound'),
            ([(0, 365), (365, 729)], 'malformed'),
            ([(0, 365), (365, 730), (730, 800)], 'malformed'),
        )
        for bounds, message in cases:
            with self.subTest(bounds=bounds):
                for path in self.root.glob('*.nc'):
                    path.unlink()
                self.make('0204', bounds)
                with self.assertRaisesRegex(ValueError, message):
                    audit_annual_h0(self.root, self.case, 201, 2)


if __name__ == '__main__':
    unittest.main()
