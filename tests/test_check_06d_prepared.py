import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_06d_prepared import history_fields


class WrappedHistoryListTest(unittest.TestCase):
    def test_cime_wrapped_annual_list(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'lnd_in'
            path.write_text("hist_fincl1 = 'GPP', 'TOTSOMC',\n"
                            "    'SOIL3C', 'TOTSOMN'\n"
                            "hist_mfilt = 1\n")
            self.assertEqual(history_fields(path, 'hist_fincl1'),
                             ['GPP', 'TOTSOMC', 'SOIL3C', 'TOTSOMN'])

    def test_malformed_continuation_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'lnd_in'
            path.write_text("hist_fincl1 = 'GPP',\n    'TOTSOMC', invalid\n"
                            "hist_mfilt = 1\n")
            with self.assertRaisesRegex(ValueError, 'malformed hist_fincl1'):
                history_fields(path, 'hist_fincl1')


if __name__ == '__main__':
    unittest.main()
