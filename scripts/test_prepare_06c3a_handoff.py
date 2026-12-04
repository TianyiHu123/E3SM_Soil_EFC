"""Scheduler-free, synthetic fail-closed tests for the 06C3-A source handoff."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from prepare_06c3a_handoff import END, EPOCHS, HOURS, START, UNITS, validate_inventory, validate_member


class HandoffValidationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.site = 'ABBY'
        self.final = 'ABBY_06c2_native10x7_I1850CNPRDCTCBC'
        self.hist = 'ABBY_06c2_native10x7_I20TRCNPRDCTCBC'
        self.meta = {'original_root': str(self.root / 'ppe'), 'production_root': str(self.root / '06c2_native'),
                     'original_checkpoint_case': 'ABBY_ppe2_vertc_I1850CNPRDCTCBC',
                     'production_cases': [self.final, self.hist]}
        self.depths = [float(x + 1) for x in range(15)]

    def member(self, n):
        mid = f'g{n:05d}'
        row = {'site': self.site, 'member_id': mid, 'sample_row': n, 'success': True,
               'final_case': self.final, 'historical_case': self.hist,
               'source_checkpoint_dir': str(self.root / 'ppe' / self.site / 'UQ' /
                                            self.meta['original_checkpoint_case'] / mid),
               'source_reference_case': self.meta['original_checkpoint_case'],
               'source_reference_date': '0201-01-01', 'active_soil_column': 0,
               'active_decomposition_layer_indices': list(range(10)), 'levgrnd_m': self.depths,
               'spinup_windows': {'full': [201, 210, 87600], 'last_six': [205, 210, 52560],
                                  'last_year': [210, 210, 8760]},
               'historical_window': [2018, 2024, 61320],
               'spinup_annual_h0': {'annual_intervals': 10, 'start': '0201-01-01', 'end': '0211-01-01'},
               'parameters': {}, 'products': {}}
        for stage, case, date in [('spinup', self.final, '0211-01-01-00000'),
                                  ('historical', self.hist, '2025-01-01-00000')]:
            run = self.root / '06c2_native' / self.site / 'runs/UQ' / case / mid
            row[f'{stage}_run_dir'] = str(run)
            row[f'{stage}_terminal_land_restart'] = str(run / f'{case}.elm.r.{date}.nc')
            row['parameters'][stage] = {'path': str(run / f'clm_params_{n:05d}.nc'),
                                        'sample_row': n, 'sha256': 'a' * 64}
            row['products'][stage] = {}
            for var, unit in UNITS.items():
                row['products'][stage][var] = {'path': str(run / f'{var}.nc'), 'calendar': 'noleap',
                    'cell_methods': 'time: mean', 'start': START[stage], 'end': END[stage],
                    'time_units': EPOCHS[stage], 'physical_hours': HOURS[stage],
                    'variable_units': unit,
                    'variable_shape': [HOURS[stage], 15, 1] if var != 'NPP' else [HOURS[stage], 1],
                    'levgrnd': 15 if var != 'NPP' else None,
                    'levgrnd_m': self.depths if var != 'NPP' else None}
        return row

    def inventory(self, rows, digest=None):
        path = self.root / 'inventory.jsonl'
        path.write_text(''.join(json.dumps(r) + '\n' for r in rows))
        digest = digest or hashlib.sha256(path.read_bytes()).hexdigest()
        return validate_inventory(path, digest, self.site, self.meta, count=2, check_files=False)

    def test_valid_complete_sequence(self):
        rows, geometry = self.inventory([self.member(1), self.member(2)])
        self.assertEqual([r['member_id'] for r in rows], ['g00001', 'g00002'])
        self.assertEqual(geometry, self.depths)

    def test_bad_digest(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.inventory([self.member(1), self.member(2)], '0' * 64)

    def test_missing_duplicate_wrong_id_or_row(self):
        cases = [[self.member(1)], [self.member(1), self.member(1)]]
        wrong = self.member(2); wrong['member_id'] = 'g00003'; cases.append([self.member(1), wrong])
        wrong = self.member(2); wrong['sample_row'] = 3; cases.append([self.member(1), wrong])
        for rows in cases:
            with self.subTest(rows=[r['member_id'] for r in rows]):
                with self.assertRaises(ValueError):
                    self.inventory(rows)

    def test_wrong_site_source_and_product_path(self):
        for field, value in [('site', 'JERC'), ('source_checkpoint_dir', '/tmp/wrong'),
                             ('spinup_run_dir', '/tmp/archive/g00001')]:
            row = self.member(1); row[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_member(row, self.site, 1, self.meta, check_files=False)
        row = self.member(1); row['products']['spinup']['TSOI']['path'] = '/tmp/pilot/TSOI.nc'
        with self.assertRaises(ValueError):
            validate_member(row, self.site, 1, self.meta, check_files=False)

    def test_bad_window_metadata_and_geometry(self):
        edits = [lambda r: r['spinup_windows']['last_six'].__setitem__(2, 52559),
                 lambda r: r['products']['historical']['NPP'].__setitem__('time_units', 'days since 0001-01-01'),
                 lambda r: r['products']['spinup']['TSOI'].__setitem__('variable_shape', [87600, 10, 1]),
                 lambda r: r.__setitem__('active_decomposition_layer_indices', list(range(1, 11)))]
        for edit in edits:
            row = self.member(1); edit(row)
            with self.subTest(row=row), self.assertRaises(ValueError):
                validate_member(row, self.site, 1, self.meta, check_files=False)
        row = self.member(2); row['levgrnd_m'] = [float(x + 2) for x in range(15)]
        for stage in ('spinup', 'historical'):
            for var in ('TSOI', 'H2OSOI'):
                row['products'][stage][var]['levgrnd_m'] = row['levgrnd_m']
        with self.assertRaisesRegex(ValueError, 'geometry'):
            validate_member(row, self.site, 2, self.meta, self.depths, check_files=False)


if __name__ == '__main__':
    unittest.main()
