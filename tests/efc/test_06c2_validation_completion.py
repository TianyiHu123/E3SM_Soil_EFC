"""Focused 06C2 validator checks for completed member launcher evidence."""
import os
import tempfile
import unittest
from pathlib import Path

from scripts.validate_06c2_production import check_completed_log_and_launcher


class CompletionEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)
        self.case = 'ABBY_test_I1850CNPRDCTCBC'
        terminal = self.run/(self.case+'.cpl.r.0211-01-01-00000.nc')
        terminal.write_bytes(b'nonempty test checkpoint')
        self.log = self.run/'cpl.log.test'
        self.log.write_text('at YMD,TOD = 02110101 0\nSUCCESSFUL TERMINATION OF CPL7-e3sm\n')
        os.utime(self.log, ns=(terminal.stat().st_mtime_ns+1,
                               terminal.stat().st_mtime_ns+1))
        self.error = self.run/'e3sm_error.txt'

    def test_completed_member_accepts_known_scheduler_messages(self):
        self.error.write_text("srun: warning: can't run 1 processes on 2 nodes, setting nnodes to 1\n"
                              'srun: error: Invalid IO init header signature\n')
        check_completed_log_and_launcher(self.run,self.case,'0211')

    def test_unknown_launcher_error_is_rejected(self):
        self.error.write_text('srun: error: model process failed\n')
        with self.assertRaisesRegex(ValueError,'unexpected compact launcher error'):
            check_completed_log_and_launcher(self.run,self.case,'0211')

    def test_dated_success_is_required(self):
        self.error.write_text('srun: error: Invalid IO init header signature\n')
        self.log.write_text('at YMD,TOD = 02060101 0\nSUCCESSFUL TERMINATION OF CPL7-e3sm\n')
        with self.assertRaisesRegex(ValueError,'no dated successful coupler termination'):
            check_completed_log_and_launcher(self.run,self.case,'0211')


if __name__ == '__main__':
    unittest.main()
