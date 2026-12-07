"""06D fail-closed population, stage, schedule, and process status checks."""
import configparser
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from scripts.validate_06d_efc import declared_schedule, verify_csv_population, verify_pickle

CAMP = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


class ProductionGate(unittest.TestCase):
    def test_wrong_member_stage_and_incomplete_population(self):
        rows=[{'site':'ABBY','member_id':f'g{i:05d}','sample_row':str(i)}
              for i in range(1,1025)]
        verify_csv_population(rows,'ABBY')
        with self.assertRaisesRegex(ValueError,'incomplete'):
            verify_csv_population(rows[:-1],'ABBY')
        rows[420]['sample_row']='420'
        with self.assertRaisesRegex(ValueError,'wrong site/member/sample row'):
            verify_csv_population(rows,'ABBY')
        matrix=np.zeros((1024,18))
        case=SimpleNamespace(nsamples=1024,samples=matrix.T,
            selected_members=list(range(1,1025)),per_variable_only=True,
            efc_stage='historical',efc_manifest_sha256='valid')
        with self.assertRaisesRegex(ValueError,'pickle identity'):
            verify_pickle(case,'spinup',matrix,'valid','ABBY')
        case.efc_stage='spinup';case.selected_members.pop()
        with self.assertRaisesRegex(ValueError,'pickle identity'):
            verify_pickle(case,'spinup',matrix,'valid','ABBY')

    def test_site_dependent_historical_duration(self):
        cfg=configparser.ConfigParser(interpolation=None)
        cfg.read(CAMP/'configs/ABBY_ppe2_vertc_efc_l3s3.cfg')
        forcing=json.loads((CAMP/'log/06c3c_forcing_summary.json').read_text())
        native=json.loads((CAMP/'log/06c2_completion_summary.json').read_text())
        cfg['run_lengths']['nyears_trans']='5'
        forcing['sites'][0]['schedule']['historical_end']='2022-12-31'
        forcing['sites'][0]['schedule']['historical_days']=5*365
        native['sites'][0]['stage_schedule']['historical_end']='2023-01-01'
        self.assertEqual(declared_schedule(cfg,'ABBY',forcing,native)['historical_years'],5)
        cfg['run_lengths']['nyears_trans']='6'
        with self.assertRaisesRegex(ValueError,'duration'):
            declared_schedule(cfg,'ABBY',forcing,native)

    def test_cli_failure_writes_evidence_and_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as root:
            out=Path(root)/'attempt'
            proc=subprocess.run([PYTHON,str(CAMP/'scripts/validate_06d_efc.py'),
                '--site','ABBY','--config',str(Path(root)/'missing.cfg'),
                '--root',root,'--mode','readiness','--members','1',
                '--output-dir',str(out)],capture_output=True,text=True)
            self.assertNotEqual(proc.returncode,0)
            failure=json.loads((out/'validation_failure.json').read_text())
            self.assertFalse(failure['accepted'])
            self.assertIn('config missing',failure['error'])


if __name__=='__main__':
    unittest.main()
